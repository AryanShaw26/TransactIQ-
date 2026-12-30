import math
import statistics
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo

FEATURE_ORDER: tuple[str, ...] = (
    "cnt_10m",
    "cnt_1h",
    "cnt_24h",
    "sum_1h",
    "amt_z",
    "amt_over_limit_ratio",
    "new_vendor",
    "country_changed",
    "hours_since_last",
    "hour_local",
    "is_weekend",
    "vendor_cnt_24h",
    "near_limit_cnt_1h",
    "is_round_amount",
    "dup_invoice",
)

SEEN_TTL_SECONDS = 86_400
INV_TTL_SECONDS = 30 * 86_400
WINDOW_10M = 600
WINDOW_1H = 3_600
WINDOW_24H = 86_400
RESERVOIR_MAX = 2_000
RESERVOIR_CACHE_TTL = 60
RESERVOIR_MIN_FOR_P95 = 200


def _parse_occurred_at(raw: str | datetime) -> datetime:
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=UTC) if raw.tzinfo is None else raw.astimezone(UTC)
    dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    return dt.replace(tzinfo=UTC) if dt.tzinfo is None else dt.astimezone(UTC)


def _decode(val: Any) -> str:
    if isinstance(val, bytes):
        return val.decode("utf-8")
    return str(val)


def get_company_p95(rds: Any, company_id: str, new_amount: float | None = None, *, update: bool = False) -> float | None:
    """Return company P95 (or 3x median fallback when < 200 samples), cached 60s in Redis."""
    cache_key = f"p95cache:{company_id}"
    res_key = f"reservoir:{company_id}"

    if update and new_amount is not None:
        pipe = rds.pipeline(transaction=False)
        pipe.lpush(res_key, f"{new_amount:.2f}")
        pipe.ltrim(res_key, 0, RESERVOIR_MAX - 1)
        pipe.execute()

    cached = rds.get(cache_key)
    if cached is not None:
        try:
            return float(_decode(cached))
        except ValueError:
            pass

    raw_vals = rds.lrange(res_key, 0, RESERVOIR_MAX - 1)
    if not raw_vals:
        return None
    vals = sorted(float(_decode(v)) for v in raw_vals)
    if len(vals) < RESERVOIR_MIN_FOR_P95:
        est = round(3.0 * statistics.median(vals), 2)
    else:
        idx = min(len(vals) - 1, math.ceil(0.95 * len(vals)) - 1)
        est = round(vals[idx], 2)

    rds.set(cache_key, str(est), ex=RESERVOIR_CACHE_TTL)
    return est


def build_features(
    rds: Any,
    event: dict[str, Any],
    *,
    approval_limit: float = 10_000.0,
    timezone_name: str = "Asia/Kolkata",
) -> dict[str, Any]:
    """Compute the exact 15 online features using pipelined Redis operations.

    Deduplicates BEFORE updating state via ``SET seen:{company}:{txn_id} NX EX 86400``.
    Returns a dict containing:
      - ``features``: dict[str, float] keyed by FEATURE_ORDER
      - ``vector``: list[float] in exact FEATURE_ORDER
      - ``duplicate_event``: bool (True if txn_id was already seen)
      - ``company_p95``: float | None
    """
    company_id = str(event["company_id"])
    emp_id = str(event["employee_id"])
    vendor_id = str(event["vendor_id"])
    txn_id = str(event["txn_id"])
    amount = float(event["amount"])
    country_raw = event.get("country")
    country_clean = str(country_raw).strip().upper() if country_raw is not None else ""
    has_valid_country = len(country_clean) == 2 and country_clean.isalpha()
    country = country_clean if has_valid_country else ""

    invoice_raw = event.get("invoice_no")
    invoice_canonical = str(invoice_raw).strip().upper() if invoice_raw is not None else ""
    if not invoice_canonical:
        invoice_canonical = ""
    occurred_dt = _parse_occurred_at(event["occurred_at"])
    ts = occurred_dt.timestamp()

    tz = ZoneInfo(timezone_name)
    local_dt = occurred_dt.astimezone(tz)
    hour_local = float(local_dt.hour)
    is_weekend = 1.0 if local_dt.weekday() >= 5 else 0.0
    is_round_amount = 1.0 if amount >= 100.0 and (amount % 100.0 == 0.0) else 0.0

    limit_val = max(float(approval_limit), 1.0)
    amt_over_limit_ratio = round(amount / limit_val, 4)
    is_near_limit = 0.80 * limit_val <= amount < limit_val

    seen_key = f"seen:{company_id}:{txn_id}"
    vel_key = f"vel:{company_id}:{emp_id}"
    stats_key = f"stats:{company_id}:{emp_id}"
    vendor_stats_key = f"vendorstats:{company_id}:{vendor_id}"
    pair_stats_key = f"pairstats:{company_id}:{emp_id}:{vendor_id}"
    vendor_vel_key = f"vendorvel:{company_id}:{vendor_id}"
    pair_vel_key = f"pairvel:{company_id}:{emp_id}:{vendor_id}"
    vendors_key = f"vendors:{company_id}:{emp_id}"
    last_key = f"last:{company_id}:{emp_id}"
    inv_key = f"inv:{company_id}:{vendor_id}:{invoice_canonical}" if invoice_canonical else None

    # Deduplicate BEFORE mutating state
    is_new_event = bool(rds.set(seen_key, "1", nx=True, ex=SEEN_TTL_SECONDS))

    # Pipelined read of current tenant-prefixed state
    pipe = rds.pipeline(transaction=False)
    velocity_upper_bound = ts if not is_new_event else f"({ts}"
    pipe.zrangebyscore(vel_key, ts - WINDOW_24H, velocity_upper_bound, withscores=True)
    pipe.zrangebyscore(vendor_vel_key, ts - 30 * WINDOW_24H, velocity_upper_bound, withscores=True)
    pipe.zrangebyscore(pair_vel_key, ts - 30 * WINDOW_24H, velocity_upper_bound, withscores=True)
    pipe.hgetall(stats_key)
    pipe.hgetall(vendor_stats_key)
    pipe.hgetall(pair_stats_key)
    pipe.sismember(vendors_key, vendor_id)
    pipe.hgetall(last_key)
    if inv_key:
        if is_new_event:
            pipe.set(inv_key, txn_id, nx=True, ex=INV_TTL_SECONDS)
        else:
            pipe.exists(inv_key)
    else:
        pipe.ping()
    (
        vel_entries,
        vendor_vel_entries,
        pair_vel_entries,
        raw_stats,
        raw_vendor_stats,
        raw_pair_stats,
        is_known_vendor,
        raw_last,
        inv_res,
    ) = pipe.execute()

    # Velocity aggregates
    cnt_10m = 0
    cnt_1h = 0
    cnt_24h = 0
    sum_1h = 0.0
    near_limit_cnt_1h = 0
    vendors_24h: set[str] = set()

    for member_raw, score in vel_entries:
        member = _decode(member_raw)
        parts = member.split("|")
        m_amt = float(parts[1]) if len(parts) > 1 else 0.0
        m_vendor = parts[2] if len(parts) > 2 else ""
        m_near = (parts[3] == "1") if len(parts) > 3 else False
        age = ts - float(score)

        if 0 <= age <= WINDOW_24H:
            cnt_24h += 1
            if m_vendor:
                vendors_24h.add(m_vendor)
        if 0 <= age <= WINDOW_1H:
            cnt_1h += 1
            sum_1h += m_amt
            if m_near:
                near_limit_cnt_1h += 1
        if 0 <= age <= WINDOW_10M:
            cnt_10m += 1

    # Employee historical stats (Welford online mean/variance)
    stats_map = {_decode(k): _decode(v) for k, v in (raw_stats or {}).items()}
    stats_last_ts = float(stats_map["ts"]) if "ts" in stats_map else None
    state_is_before_event = stats_last_ts is None or stats_last_ts < ts
    n_prev = int(float(stats_map.get("n", "0"))) if state_is_before_event else 0
    mean_prev = float(stats_map.get("mean", "0.0")) if state_is_before_event else 0.0
    m2_prev = float(stats_map.get("m2", "0.0")) if state_is_before_event else 0.0
    if n_prev >= 5:
        variance = max(m2_prev / (n_prev - 1), 0.0)
        std = math.sqrt(variance)
        amt_z = round((amount - mean_prev) / std, 4) if std > 1e-6 else 0.0
    else:
        amt_z = 0.0

    def _history_from_entries(entries: list[Any]) -> tuple[dict[str, int], dict[str, float]]:
        counts = {label: 0 for label in ("1h", "24h", "7d", "30d")}
        sums = {label: 0.0 for label in ("1h", "24h", "7d", "30d")}
        for member_raw, score in entries:
            member = _decode(member_raw)
            parts = member.split("|")
            amount_value = float(parts[1]) if len(parts) > 1 else 0.0
            age = ts - float(score)
            if age < 0:
                continue
            if age <= WINDOW_1H:
                counts["1h"] += 1
                sums["1h"] += amount_value
            if age <= WINDOW_24H:
                counts["24h"] += 1
                sums["24h"] += amount_value
            if age <= 7 * WINDOW_24H:
                counts["7d"] += 1
                sums["7d"] += amount_value
            if age <= 30 * WINDOW_24H:
                counts["30d"] += 1
                sums["30d"] += amount_value
        return counts, {label: round(value, 2) for label, value in sums.items()}

    employee_window_counts, employee_window_sums = _history_from_entries(vel_entries)
    vendor_window_counts, vendor_window_sums = _history_from_entries(vendor_vel_entries)
    pair_window_counts, pair_window_sums = _history_from_entries(pair_vel_entries)

    vendor_stats = {_decode(k): _decode(v) for k, v in (raw_vendor_stats or {}).items()}
    pair_stats = {_decode(k): _decode(v) for k, v in (raw_pair_stats or {}).items()}
    vendor_state_is_before_event = float(vendor_stats.get("ts", "-inf")) < ts
    pair_state_is_before_event = float(pair_stats.get("ts", "-inf")) < ts
    vendor_count = int(float(vendor_stats.get("n", "0"))) if vendor_state_is_before_event else 0
    vendor_mean = float(vendor_stats.get("mean", "0.0")) if vendor_count else None
    vendor_max = float(vendor_stats.get("max", "0.0")) if vendor_count else None
    pair_count = int(float(pair_stats.get("n", "0"))) if pair_state_is_before_event else 0
    pair_mean = float(pair_stats.get("mean", "0.0")) if pair_count else None
    pair_max = float(pair_stats.get("max", "0.0")) if pair_count else None

    # Vendor novelty
    new_vendor = 0.0 if bool(is_known_vendor) else 1.0

    # Last transaction travel / recency (strictly prior events only; ignore missing/invalid country)
    last_map = {_decode(k): _decode(v) for k, v in (raw_last or {}).items()}
    last_ts = float(last_map["ts"]) if "ts" in last_map else None
    last_country = str(last_map.get("country") or "").strip().upper()
    last_country_valid = len(last_country) == 2 and last_country.isalpha()
    if last_ts is not None and last_ts < ts:
        hours_since_last = round((ts - last_ts) / 3600.0, 4)
        country_changed = 1.0 if (has_valid_country and last_country_valid and last_country != country) else 0.0
    else:
        hours_since_last = -1.0
        country_changed = 0.0

    # Duplicate invoice check
    if inv_key:
        if is_new_event:
            dup_invoice = 0.0 if bool(inv_res) else 1.0
        else:
            dup_invoice = 0.0
    else:
        dup_invoice = 0.0

    # Include current event in counts for downstream rules only on first sighting
    # (for duplicate replay, return the snapshot without mutating state)
    company_p95 = get_company_p95(rds, company_id, amount, update=is_new_event)

    if is_new_event:
        new_n = n_prev + 1
        delta = amount - mean_prev
        new_mean = mean_prev + delta / new_n
        delta2 = amount - new_mean
        new_m2 = m2_prev + delta * delta2

        old_employee_max = float(stats_map.get("max", "0.0"))
        new_employee_max = max(old_employee_max, amount) if n_prev else amount

        vendor_n_prev = vendor_count
        vendor_mean_prev = float(vendor_stats.get("mean", "0.0")) if vendor_count else 0.0
        vendor_max_prev = float(vendor_stats.get("max", "0.0")) if vendor_count else 0.0
        vendor_new_n = vendor_n_prev + 1
        vendor_new_mean = vendor_mean_prev + (amount - vendor_mean_prev) / vendor_new_n
        vendor_new_max = max(vendor_max_prev, amount) if vendor_n_prev else amount

        pair_n_prev = pair_count
        pair_mean_prev = float(pair_stats.get("mean", "0.0")) if pair_count else 0.0
        pair_max_prev = float(pair_stats.get("max", "0.0")) if pair_count else 0.0
        pair_new_n = pair_n_prev + 1
        pair_new_mean = pair_mean_prev + (amount - pair_mean_prev) / pair_new_n
        pair_new_max = max(pair_max_prev, amount) if pair_n_prev else amount

        vel_member = f"{txn_id}|{amount:.2f}|{vendor_id}|{1 if is_near_limit else 0}"
        wpipe = rds.pipeline(transaction=False)
        wpipe.zadd(vel_key, {vel_member: ts})
        wpipe.zremrangebyscore(vel_key, "-inf", ts - WINDOW_24H - 60)
        wpipe.expire(vel_key, WINDOW_24H + 3600)
        wpipe.zadd(vendor_vel_key, {vel_member: ts})
        wpipe.zremrangebyscore(vendor_vel_key, "-inf", ts - 30 * WINDOW_24H - 60)
        wpipe.expire(vendor_vel_key, 30 * WINDOW_24H + 3600)
        wpipe.zadd(pair_vel_key, {vel_member: ts})
        wpipe.zremrangebyscore(pair_vel_key, "-inf", ts - 30 * WINDOW_24H - 60)
        wpipe.expire(pair_vel_key, 30 * WINDOW_24H + 3600)
        wpipe.hset(stats_key, mapping={"n": str(new_n), "mean": f"{new_mean:.6f}", "m2": f"{new_m2:.6f}", "max": f"{new_employee_max:.6f}", "ts": f"{ts:.3f}"})
        wpipe.hset(vendor_stats_key, mapping={"n": str(vendor_new_n), "mean": f"{vendor_new_mean:.6f}", "max": f"{vendor_new_max:.6f}", "ts": f"{ts:.3f}"})
        wpipe.hset(pair_stats_key, mapping={"n": str(pair_new_n), "mean": f"{pair_new_mean:.6f}", "max": f"{pair_new_max:.6f}", "ts": f"{ts:.3f}"})
        wpipe.sadd(vendors_key, vendor_id)
        if last_ts is None or ts >= last_ts:
            last_mapping = {"ts": f"{ts:.3f}"}
            if has_valid_country:
                last_mapping["country"] = country
            elif last_country_valid:
                last_mapping["country"] = last_country
            wpipe.hset(last_key, mapping=last_mapping)
        wpipe.execute()

    features: dict[str, Any] = {
        "cnt_10m": float(cnt_10m),
        "cnt_1h": float(cnt_1h),
        "cnt_24h": float(cnt_24h),
        "sum_1h": round(sum_1h, 2),
        "amount": amount,
        "hour": float(hour_local),
        "weekday": float(local_dt.weekday()),
        "month": float(local_dt.month),
        "is_off_hours": 1.0 if hour_local < 6 or hour_local >= 22 else 0.0,
        "employee_prior_count": float(n_prev),
        "employee_prior_avg_amount": round(mean_prev, 2) if n_prev else None,
        "employee_prior_max_amount": float(stats_map.get("max", "0.0")) if n_prev else None,
        "employee_prior_1h_count": float(employee_window_counts["1h"]),
        "employee_prior_1h_sum": employee_window_sums["1h"],
        "employee_prior_24h_count": float(employee_window_counts["24h"]),
        "employee_prior_24h_sum": employee_window_sums["24h"],
        "employee_prior_7d_count": float(employee_window_counts["7d"]),
        "employee_prior_7d_sum": employee_window_sums["7d"],
        "employee_prior_30d_count": float(employee_window_counts["30d"]),
        "employee_prior_30d_sum": employee_window_sums["30d"],
        "vendor_prior_count": float(vendor_count),
        "vendor_prior_avg_amount": round(vendor_mean, 2) if vendor_mean is not None else None,
        "vendor_prior_max_amount": vendor_max,
        "vendor_prior_1h_count": float(vendor_window_counts["1h"]),
        "vendor_prior_1h_sum": vendor_window_sums["1h"],
        "vendor_prior_24h_count": float(vendor_window_counts["24h"]),
        "vendor_prior_24h_sum": vendor_window_sums["24h"],
        "vendor_prior_7d_count": float(vendor_window_counts["7d"]),
        "vendor_prior_7d_sum": vendor_window_sums["7d"],
        "vendor_prior_30d_count": float(vendor_window_counts["30d"]),
        "vendor_prior_30d_sum": vendor_window_sums["30d"],
        "employee_vendor_prior_count": float(pair_count),
        "employee_vendor_prior_avg_amount": round(pair_mean, 2) if pair_mean is not None else None,
        "employee_vendor_prior_max_amount": pair_max,
        "employee_vendor_prior_1h_count": float(pair_window_counts["1h"]),
        "employee_vendor_prior_1h_sum": pair_window_sums["1h"],
        "employee_vendor_prior_24h_count": float(pair_window_counts["24h"]),
        "employee_vendor_prior_24h_sum": pair_window_sums["24h"],
        "employee_vendor_prior_7d_count": float(pair_window_counts["7d"]),
        "employee_vendor_prior_7d_sum": pair_window_sums["7d"],
        "employee_vendor_prior_30d_count": float(pair_window_counts["30d"]),
        "employee_vendor_prior_30d_sum": pair_window_sums["30d"],
        "amount_vs_employee_prior_avg": round(amount / mean_prev, 4) if n_prev and mean_prev > 0 else None,
        "amount_vs_vendor_prior_avg": round(amount / vendor_mean, 4) if vendor_count and vendor_mean and vendor_mean > 0 else None,
        "prior_pair_count": float(pair_count),
        "prior_pair_avg_amount": round(pair_mean, 2) if pair_mean is not None else None,
        "prior_pair_max_amount": pair_max,
        "prior_30d_count": float(pair_window_counts["30d"]),
        "prior_30d_sum": pair_window_sums["30d"],
        "amt_z": amt_z,
        "amt_over_limit_ratio": amt_over_limit_ratio,
        "new_vendor": new_vendor,
        "country_changed": country_changed,
        "hours_since_last": hours_since_last,
        "hour_local": hour_local,
        "is_weekend": is_weekend,
        "vendor_cnt_24h": float(len(vendors_24h)),
        "near_limit_cnt_1h": float(near_limit_cnt_1h),
        "is_round_amount": is_round_amount,
        "dup_invoice": dup_invoice,
    }
    vector = [features[name] for name in FEATURE_ORDER]
    return {
        "features": features,
        "vector": vector,
        "duplicate_event": not is_new_event,
        "company_p95": company_p95,
    }
