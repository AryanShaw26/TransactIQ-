import json
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any


def _decode(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8")
    return str(value)


@dataclass(frozen=True)
class VendorHistory:
    prior_count: int
    prior_sum: float
    prior_mean: float | None
    prior_max: float | None
    count_1h: int
    sum_1h: float
    count_24h: int
    sum_24h: float
    count_7d: int
    sum_7d: float
    count_30d: int
    sum_30d: float
    distinct_employees: int
    unit_price_sum: float
    unit_price_count: int
    unit_price_mean: float | None
    duplicate_invoice_count: int
    onboarding_age_days: float | None


class VendorHistoryStore:
    def __init__(self, redis: Any, database_url: str | None = None) -> None:
        self.redis = redis
        self.database_url = database_url

    def _connect(self) -> Any:
        if not self.database_url:
            raise RuntimeError("PostgreSQL database URL is unavailable")
        import psycopg

        pg_url = self.database_url.replace("postgresql+psycopg://", "postgresql://")
        return psycopg.connect(pg_url, connect_timeout=2)

    def replayed(self, company_id: str, txn_id: str) -> bool:
        key = f"invoice_seen:{company_id}:{txn_id}"
        try:
            if self.redis.get(key):
                return True
        except Exception:
            pass

        if not self.database_url:
            return False
        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "SELECT 1 FROM vendor_history_processed "
                        "WHERE company_id = %s AND txn_id = %s",
                        (company_id, txn_id),
                    )
                    return cur.fetchone() is not None
        except Exception:
            return False

    def mark_replayed(
        self,
        company_id: str,
        txn_id: str,
        pre_event_snapshot: dict[str, Any],
    ) -> bool:
        key = f"invoice_seen:{company_id}:{txn_id}"
        try:
            created = bool(self.redis.set(key, "1", nx=True, ex=30 * 86_400))
        except Exception:
            created = False

        if not self.database_url:
            return created

        try:
            with self._connect() as conn:
                with conn.cursor() as cur:
                    cur.execute(
                        "INSERT INTO vendor_history_processed "
                        "(company_id, txn_id, domain, pre_event_snapshot) "
                        "VALUES (%s, %s, 'vendor_invoice', %s::jsonb) "
                        "ON CONFLICT (company_id, txn_id) DO NOTHING",
                        (
                            company_id,
                            txn_id,
                            json.dumps(pre_event_snapshot, sort_keys=True),
                        ),
                    )
                    inserted = cur.rowcount == 1
                conn.commit()
            return created or inserted
        except Exception:
            return created

    def get_history(
        self,
        company_id: str,
        vendor_id: str,
        ts: datetime,
        invoice_number: str | None = None,
    ) -> VendorHistory:
        if not self.database_url:
            raise RuntimeError("PostgreSQL database URL is unavailable")

        epoch = ts.timestamp()
        with self._connect() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*) AS prior_count,
                        COALESCE(SUM(amount::double precision ORDER BY occurred_at, txn_id), 0)::double precision AS prior_sum,
                        COALESCE(MAX(amount), NULL)::double precision AS prior_max,
                        COUNT(*) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '1 hour'
                        ) AS count_1h,
                        COALESCE(SUM(amount::double precision ORDER BY occurred_at, txn_id) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '1 hour'
                        ), 0)::double precision AS sum_1h,
                        COUNT(*) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '24 hours'
                        ) AS count_24h,
                        COALESCE(SUM(amount::double precision ORDER BY occurred_at, txn_id) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '24 hours'
                        ), 0)::double precision AS sum_24h,
                        COUNT(*) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '7 days'
                        ) AS count_7d,
                        COALESCE(SUM(amount::double precision ORDER BY occurred_at, txn_id) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '7 days'
                        ), 0)::double precision AS sum_7d,
                        COUNT(*) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '30 days'
                        ) AS count_30d,
                        COALESCE(SUM(amount::double precision ORDER BY occurred_at, txn_id) FILTER (
                            WHERE occurred_at >= %s::timestamptz - INTERVAL '30 days'
                        ), 0)::double precision AS sum_30d,
                        COUNT(DISTINCT NULLIF(employee_id, '')) AS distinct_employees
                    FROM transactions
                    WHERE company_id = %s
                      AND vendor_id = %s
                      AND occurred_at < %s::timestamptz
                    """,
                    (
                        ts,
                        ts,
                        ts,
                        ts,
                        ts,
                        ts,
                        ts,
                        ts,
                        company_id,
                        vendor_id,
                        ts,
                    ),
                )
                row = cur.fetchone()

                cur.execute(
                    """
                    SELECT vi.invoice_id, ii.unit_price
                    FROM vendor_invoice_items ii
                    JOIN vendor_invoices vi
                      ON vi.company_id = ii.company_id
                     AND vi.invoice_id = ii.invoice_id
                    WHERE ii.company_id = %s
                      AND vi.vendor_id = %s
                      AND vi.occurred_at < %s::timestamptz
                    ORDER BY vi.occurred_at ASC, vi.invoice_id ASC, ii.invoice_item_id ASC
                    """,
                    (company_id, vendor_id, ts),
                )
                unit_rows = cur.fetchall()

                cur.execute(
                    """
                    SELECT COUNT(*)
                    FROM vendor_invoices
                    WHERE company_id = %s
                      AND vendor_id = %s
                      AND invoice_number = %s
                      AND occurred_at < %s::timestamptz
                    """,
                    (company_id, vendor_id, invoice_number, ts),
                )
                duplicate_row = cur.fetchone() if invoice_number else (0,)

                cur.execute(
                    """
                    SELECT onboarding_date
                    FROM vendors
                    WHERE company_id = %s AND vendor_id = %s
                    """,
                    (company_id, vendor_id),
                )
                onboarding_row = cur.fetchone()

                cur.execute(
                    """
                    SELECT txn_id, amount, occurred_at
                    FROM transactions
                    WHERE company_id = %s
                      AND vendor_id = %s
                      AND occurred_at >= %s::timestamptz - INTERVAL '30 days'
                      AND occurred_at < %s::timestamptz
                    ORDER BY occurred_at ASC
                    """,
                    (company_id, vendor_id, ts, ts),
                )
                window_rows = cur.fetchall()

        prior_count = int(row[0])
        prior_sum = float(row[1])
        prior_max = float(row[2]) if row[2] is not None else None
        prior_mean = prior_sum / prior_count if prior_count else None
        unit_price_sum = 0.0
        unit_price_count = 0
        current_invoice = None
        current_invoice_prices: list[float] = []
        for invoice_id, unit_price in unit_rows:
            if invoice_id != current_invoice and current_invoice is not None:
                unit_price_sum += sum(current_invoice_prices)
                unit_price_count += len(current_invoice_prices)
                current_invoice_prices = []
            current_invoice = invoice_id
            current_invoice_prices.append(float(unit_price))
        if current_invoice_prices:
            unit_price_sum += sum(current_invoice_prices)
            unit_price_count += len(current_invoice_prices)
        unit_price_mean = (
            unit_price_sum / unit_price_count
            if unit_price_count
            else None
        )
        onboarding_age = None
        if onboarding_row and onboarding_row[0]:
            onboarding = onboarding_row[0]
            if onboarding.tzinfo is None:
                delta_seconds = (ts.replace(tzinfo=None) - onboarding).total_seconds()
            else:
                delta_seconds = (ts - onboarding).total_seconds()
            onboarding_age = max(0.0, delta_seconds / 86400.0)

        history = VendorHistory(
            prior_count=prior_count,
            prior_sum=prior_sum,
            prior_mean=prior_mean,
            prior_max=prior_max,
            count_1h=int(row[3]),
            sum_1h=float(row[4]),
            count_24h=int(row[5]),
            sum_24h=float(row[6]),
            count_7d=int(row[7]),
            sum_7d=float(row[8]),
            count_30d=int(row[9]),
            sum_30d=float(row[10]),
            distinct_employees=int(row[11]),
            unit_price_sum=unit_price_sum,
            unit_price_count=unit_price_count,
            unit_price_mean=unit_price_mean,
            duplicate_invoice_count=int(duplicate_row[0]),
            onboarding_age_days=onboarding_age,
        )
        self._cache_history(
            company_id,
            vendor_id,
            ts,
            history,
            invoice_number,
            window_rows,
        )
        return history

    def _cache_history(
        self,
        company_id: str,
        vendor_id: str,
        ts: datetime,
        history: VendorHistory,
        invoice_number: str | None,
        window_rows: list[Any],
    ) -> None:
        zset_key = f"invoice_vendor:{company_id}:{vendor_id}:30d"
        stats_key = f"invoice_vendor_stats:{company_id}:{vendor_id}"
        unit_key = f"invoice_vendor_unit_price:{company_id}:{vendor_id}"
        recovered_key = f"invoice_recovered_at:{company_id}:{vendor_id}"
        try:
            pipe = self.redis.pipeline(transaction=False)
            pipe.delete(zset_key)
            for row in window_rows:
                member = f"{row[0]}|{float(row[1]):.2f}"
                pipe.zadd(zset_key, {member: row[2].timestamp()})
            pipe.hset(
                stats_key,
                mapping={
                    "count": str(history.prior_count),
                    "sum": f"{history.prior_sum:.6f}",
                    "mean": "" if history.prior_mean is None else f"{history.prior_mean:.6f}",
                    "max": "" if history.prior_max is None else f"{history.prior_max:.6f}",
                    "latest_ts": f"{ts.timestamp():.3f}",
                },
            )
            pipe.hset(
                unit_key,
                mapping={
                    "sum": f"{history.unit_price_sum:.6f}",
                    "count": str(history.unit_price_count),
                    "mean": "" if history.unit_price_mean is None else f"{history.unit_price_mean:.6f}",
                },
            )
            if invoice_number:
                duplicate_key = (
                    f"invoice_duplicate:{company_id}:{vendor_id}:{invoice_number}"
                )
                if history.duplicate_invoice_count > 0:
                    pipe.set(
                        duplicate_key,
                        str(history.duplicate_invoice_count),
                        ex=30 * 86_400,
                    )
                else:
                    pipe.delete(duplicate_key)
            pipe.set(recovered_key, f"{ts.timestamp():.3f}", ex=30 * 86_400)
            pipe.expire(zset_key, 30 * 86_400)
            pipe.expire(stats_key, 30 * 86_400)
            pipe.expire(unit_key, 30 * 86_400)
            pipe.execute()
        except Exception:
            return

    def recover(
        self,
        company_id: str,
        vendor_id: str,
        ts: datetime,
        invoice_number: str | None = None,
    ) -> VendorHistory:
        return self.get_history(company_id, vendor_id, ts, invoice_number)
