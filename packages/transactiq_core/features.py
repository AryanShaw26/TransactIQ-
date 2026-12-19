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
    country = str(event.get("country") or "IN").upper()
    invoice_no = event.get("invoice_no")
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
    vendors_key = f"vendors:{company_id}:{emp_id}"
    last_key = f"last:{company_id}:{emp_id}"
    inv_key = f"inv:{company_id}:{vendor_id}:{invoice_no}" if invoice_no else None

    # Deduplicate BEFORE mutating state
    is_new_event = bool(rds.set(seen_key, "1", nx=True, ex=SEEN_TTL_SECONDS))

    # Pipelined read of current tenant-prefixed state
    pipe = rds.pipeline(transaction=False)
    pipe.zrangebyscore(vel_key, ts - WINDOW_24H, ts, withscores=True)
    pipe.hgetall(stats_key)
    pipe.sismember(vendors_key, vendor_id)
    pipe.hgetall(last_key)
    if inv_key:
        if is_new_event:
            pipe.set(inv_key, txn_id, nx=True, ex=INV_TTL_SECONDS)
        else:
            pipe.exists(inv_key)
    else:
        pipe.ping()
    vel_entries, raw_stats, is_known_vendor, raw_last, inv_res = pipe.execute()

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
    n_prev = int(float(stats_map.get("n", "0")))
    mean_prev = float(stats_map.get("mean", "0.0"))
    m2_prev = float(stats_map.get("m2", "0.0"))
    if n_prev >= 5:
        variance = max(m2_prev / (n_prev - 1), 0.0)
        std = math.sqrt(variance)
        amt_z = round((amount - mean_prev) / std, 4) if std > 1e-6 else 0.0
    else:
        amt_z = 0.0

    # Vendor novelty
    new_vendor = 0.0 if bool(is_known_vendor) else 1.0

    # Last transaction travel / recency
    last_map = {_decode(k): _decode(v) for k, v in (raw_last or {}).items()}
    last_ts = float(last_map["ts"]) if "ts" in last_map else None
    last_country = last_map.get("country")
    if last_ts is not None:
        hours_since_last = round(max(0.0, (ts - last_ts) / 3600.0), 4)
        country_changed = 1.0 if (last_country and last_country != country) else 0.0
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

        vel_member = f"{txn_id}|{amount:.2f}|{vendor_id}|{1 if is_near_limit else 0}"
        wpipe = rds.pipeline(transaction=False)
        wpipe.zadd(vel_key, {vel_member: ts})
        wpipe.zremrangebyscore(vel_key, "-inf", ts - WINDOW_24H - 60)
        wpipe.expire(vel_key, WINDOW_24H + 3600)
        wpipe.hset(stats_key, mapping={"n": str(new_n), "mean": f"{new_mean:.6f}", "m2": f"{new_m2:.6f}"})
        wpipe.sadd(vendors_key, vendor_id)
        wpipe.hset(last_key, mapping={"ts": f"{ts:.3f}", "country": country})
        wpipe.execute()

    features: dict[str, float] = {
        "cnt_10m": float(cnt_10m),
        "cnt_1h": float(cnt_1h),
        "cnt_24h": float(cnt_24h),
        "sum_1h": round(sum_1h, 2),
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
