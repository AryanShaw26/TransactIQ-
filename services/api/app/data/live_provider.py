import base64
import json
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from sqlalchemy import text

from app.config import get_settings
from app.data.provider import TxnFilters, UserRef
from app.db import get_session_factory
from app.errors import validation_error
from app.schemas.alert import AlertListResponse, AlertOut, AlertReviewer, AlertTransactionSummary
from app.schemas.analytics import (
    AnalyticsByCategoryOut,
    AnalyticsSummaryOut,
    AnalyticsTimeseriesOut,
    AnalyticsTopRiskOut,
    CategoryBreakdownItem,
    DecisionMix,
    TimeseriesPoint,
    TopRiskItem,
)
from app.schemas.common import AlertStatus, Severity, Window
from app.schemas.system import SystemStatsOut
from app.schemas.transaction import TransactionListResponse, TransactionOut


def _encode_cursor(dt: datetime, txn_id: UUID) -> str:
    payload = json.dumps({"s": dt.isoformat(), "t": str(txn_id)}, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def _decode_cursor(cursor: str) -> tuple[datetime, UUID]:
    try:
        padded = cursor + "=" * (-len(cursor) % 4)
        obj = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        return datetime.fromisoformat(obj["s"]), UUID(obj["t"])
    except Exception as exc:
        raise validation_error("Invalid pagination cursor.", [{"field": "cursor", "message": "Invalid cursor."}]) from exc


def _window_delta(window: Window) -> timedelta:
    if window == "1h":
        return timedelta(hours=1)
    if window == "7d":
        return timedelta(days=7)
    return timedelta(hours=24)


def _row_to_txn(r: Any) -> TransactionOut:
    reasons = r.reasons if isinstance(r.reasons, list) else (json.loads(r.reasons) if r.reasons else [])
    return TransactionOut(
        txn_id=r.txn_id,
        company_id=r.company_id,
        employee_id=r.employee_id,
        vendor_id=r.vendor_id,
        category=r.category,
        amount=Decimal(str(r.amount)),
        currency=str(r.currency).strip(),
        country=str(r.country).strip(),
        channel=r.channel,
        invoice_no=r.invoice_no,
        occurred_at=r.occurred_at,
        approver_id=r.approver_id,
        vendor_gstin=r.vendor_gstin,
        vendor_account_hash=r.vendor_account_hash,
        receipt_id=r.receipt_id,
        ingested_at=r.ingested_at,
        risk_score=r.risk_score,
        rule_score=r.rule_score,
        ml_score=r.ml_score,
        decision=r.decision,
        reasons=reasons,
        model_version=r.model_version,
        scored_at=r.scored_at,
        latency_ms=r.latency_ms,
        score_revision=r.score_revision,
        shadow_score=r.shadow_score,
    )


def _row_to_alert(r: Any) -> AlertOut:
    reasons = r.reasons if isinstance(r.reasons, list) else (json.loads(r.reasons) if r.reasons else [])
    reviewer = (
        AlertReviewer(user_id=r.reviewer_id, name=r.reviewer_name or "Reviewer")
        if r.reviewer_id is not None
        else None
    )
    return AlertOut(
        alert_id=int(r.alert_id),
        txn_id=r.txn_id,
        severity=r.severity,
        status=r.status,
        reviewer=reviewer,
        note=r.note,
        created_at=r.created_at,
        resolved_at=r.resolved_at,
        transaction=AlertTransactionSummary(
            employee_id=r.employee_id,
            vendor_id=r.vendor_id,
            category=r.category,
            amount=Decimal(str(r.amount)),
            currency=str(r.currency).strip(),
            decision=r.decision,
            risk_score=float(r.risk_score or 0.0),
            reasons=reasons,
        ),
    )


class LiveProvider:
    source: Literal["demo", "live"] = "live"

    async def list_transactions(
        self, company_id: str, filters: TxnFilters, limit: int, cursor: str | None
    ) -> TransactionListResponse:
        clauses = ["company_id = :company_id"]
        params: dict[str, Any] = {"company_id": company_id, "lim": limit + 1}

        if cursor:
            c_dt, c_tid = _decode_cursor(cursor)
            clauses.append("(scored_at, txn_id) < (:c_dt, :c_tid)")
            params["c_dt"] = c_dt
            params["c_tid"] = c_tid
        if filters.decision:
            clauses.append("decision = ANY(:decisions)")
            params["decisions"] = filters.decision
        if filters.category:
            clauses.append("category = :category")
            params["category"] = filters.category
        if filters.employee_id:
            clauses.append("employee_id = :employee_id")
            params["employee_id"] = filters.employee_id
        if filters.vendor_id:
            clauses.append("vendor_id = :vendor_id")
            params["vendor_id"] = filters.vendor_id
        if filters.date_from:
            clauses.append("occurred_at >= :date_from")
            params["date_from"] = filters.date_from
        if filters.date_to:
            clauses.append("occurred_at <= :date_to")
            params["date_to"] = filters.date_to
        if filters.search:
            clauses.append(
                "(LOWER(employee_id) LIKE :q OR LOWER(vendor_id) LIKE :q OR LOWER(CAST(txn_id AS text)) LIKE :q)"
            )
            params["q"] = f"%{filters.search.lower()}%"

        sql = text(
            f"SELECT * FROM transactions WHERE {' AND '.join(clauses)} "
            "ORDER BY scored_at DESC NULLS LAST, txn_id DESC LIMIT :lim"
        )
        async with get_session_factory()() as session:
            rows = (await session.execute(sql, params)).all()

        items = [_row_to_txn(r) for r in rows]
        next_cursor = None
        if len(items) > limit:
            items = items[:limit]
            last = items[-1]
            next_cursor = _encode_cursor(last.scored_at or last.occurred_at, last.txn_id)
        return TransactionListResponse(items=items, next_cursor=next_cursor)

    async def get_transaction(self, company_id: str, txn_id: UUID) -> TransactionOut | None:
        sql = text("SELECT * FROM transactions WHERE company_id = :company_id AND txn_id = :txn_id")
        async with get_session_factory()() as session:
            row = (await session.execute(sql, {"company_id": company_id, "txn_id": txn_id})).first()
        return _row_to_txn(row) if row else None

    async def list_alerts(
        self,
        company_id: str,
        status: AlertStatus | None,
        severity: Severity | None,
        limit: int,
        cursor: str | None,
    ) -> AlertListResponse:
        clauses = ["a.company_id = :company_id"]
        params: dict[str, Any] = {"company_id": company_id, "lim": limit + 1}

        if cursor:
            c_dt, c_tid = _decode_cursor(cursor)
            clauses.append("(a.created_at, a.txn_id) < (:c_dt, :c_tid)")
            params["c_dt"] = c_dt
            params["c_tid"] = c_tid
        if status:
            clauses.append("a.status = :status")
            params["status"] = status
        if severity:
            clauses.append("a.severity = :severity")
            params["severity"] = severity

        sql = text(
            f"""
            SELECT a.alert_id, a.txn_id, a.severity, a.status, a.reviewer_id, a.note,
                   a.created_at, a.resolved_at,
                   u.name AS reviewer_name,
                   t.employee_id, t.vendor_id, t.category, t.amount, t.currency,
                   t.decision, t.risk_score, t.reasons
            FROM alerts a
            JOIN transactions t ON t.company_id = a.company_id AND t.txn_id = a.txn_id
            LEFT JOIN users u ON u.user_id = a.reviewer_id
            WHERE {' AND '.join(clauses)}
            ORDER BY a.created_at DESC, a.txn_id DESC
            LIMIT :lim
            """
        )
        async with get_session_factory()() as session:
            rows = (await session.execute(sql, params)).all()

        items = [_row_to_alert(r) for r in rows]
        next_cursor = None
        if len(items) > limit:
            items = items[:limit]
            last = items[-1]
            next_cursor = _encode_cursor(last.created_at, last.txn_id)
        return AlertListResponse(items=items, next_cursor=next_cursor)

    async def get_alert(self, company_id: str, alert_id: int) -> AlertOut | None:
        sql = text(
            """
            SELECT a.alert_id, a.txn_id, a.severity, a.status, a.reviewer_id, a.note,
                   a.created_at, a.resolved_at,
                   u.name AS reviewer_name,
                   t.employee_id, t.vendor_id, t.category, t.amount, t.currency,
                   t.decision, t.risk_score, t.reasons
            FROM alerts a
            JOIN transactions t ON t.company_id = a.company_id AND t.txn_id = a.txn_id
            LEFT JOIN users u ON u.user_id = a.reviewer_id
            WHERE a.company_id = :company_id AND a.alert_id = :alert_id
            """
        )
        async with get_session_factory()() as session:
            row = (await session.execute(sql, {"company_id": company_id, "alert_id": alert_id})).first()
        return _row_to_alert(row) if row else None

    async def update_alert(
        self, company_id: str, alert_id: int, status: AlertStatus, note: str | None, reviewer: UserRef
    ) -> AlertOut | None:
        resolved_at = None if status == "OPEN" else datetime.now(UTC)
        reviewer_id = None if status == "OPEN" else reviewer.user_id
        update_sql = text(
            """
            UPDATE alerts
            SET status = :status, note = :note, reviewer_id = :reviewer_id, resolved_at = :resolved_at
            WHERE company_id = :company_id AND alert_id = :alert_id
            RETURNING alert_id
            """
        )
        async with get_session_factory()() as session:
            res = await session.execute(
                update_sql,
                {
                    "status": status,
                    "note": note,
                    "reviewer_id": reviewer_id,
                    "resolved_at": resolved_at,
                    "company_id": company_id,
                    "alert_id": alert_id,
                },
            )
            updated = res.first()
            if not updated:
                return None
            await session.commit()
        return await self.get_alert(company_id, alert_id)

    async def summary(self, company_id: str, window: Window) -> AnalyticsSummaryOut:
        since = datetime.now(UTC) - _window_delta(window)
        sql = text(
            """
            SELECT
                COUNT(*) AS events,
                COUNT(*) FILTER (WHERE decision = 'APPROVE') AS approve_cnt,
                COUNT(*) FILTER (WHERE decision = 'REVIEW') AS review_cnt,
                COUNT(*) FILTER (WHERE decision = 'BLOCK') AS block_cnt,
                COALESCE(percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms), 0) AS p95_ms
            FROM transactions
            WHERE company_id = :company_id AND scored_at >= :since
            """
        )
        open_sql = text(
            "SELECT COUNT(*) FROM alerts WHERE company_id = :company_id AND status = 'OPEN'"
        )
        async with get_session_factory()() as session:
            row = (await session.execute(sql, {"company_id": company_id, "since": since})).one()
            open_alerts = int((await session.execute(open_sql, {"company_id": company_id})).scalar() or 0)

        events = int(row.events or 0)
        approve = int(row.approve_cnt or 0)
        review = int(row.review_cnt or 0)
        block = int(row.block_cnt or 0)
        flagged = review + block
        flagged_pct = round((flagged / events) * 100.0, 2) if events else 0.0
        return AnalyticsSummaryOut(
            window=window,
            events=events,
            flagged=flagged,
            flagged_pct=flagged_pct,
            open_alerts=open_alerts,
            p95_latency_ms=int(round(float(row.p95_ms or 0))),
            decision_mix=DecisionMix(APPROVE=approve, REVIEW=review, BLOCK=block),
        )

    async def timeseries(self, company_id: str, window: Window) -> AnalyticsTimeseriesOut:
        since = datetime.now(UTC) - _window_delta(window)
        if window == "1h":
            bucket_label: Literal["5m", "hour", "6h"] = "5m"
            step_s = 300
        elif window == "7d":
            bucket_label = "6h"
            step_s = 21600
        else:
            bucket_label = "hour"
            step_s = 3600

        sql = text(
            """
            SELECT
                to_timestamp(floor(extract(epoch FROM scored_at) / :step_s) * :step_s) AS bucket_t,
                COUNT(*) AS events,
                COUNT(*) FILTER (WHERE decision <> 'APPROVE') AS flagged,
                COALESCE(percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms), 0) AS p95_ms
            FROM transactions
            WHERE company_id = :company_id AND scored_at >= :since
            GROUP BY bucket_t
            ORDER BY bucket_t ASC
            """
        )
        async with get_session_factory()() as session:
            rows = (
                await session.execute(sql, {"company_id": company_id, "since": since, "step_s": step_s})
            ).all()

        points = [
            TimeseriesPoint(
                t=r.bucket_t,
                events=int(r.events or 0),
                flagged=int(r.flagged or 0),
                p95_latency_ms=int(round(float(r.p95_ms or 0))),
            )
            for r in rows
        ]
        return AnalyticsTimeseriesOut(window=window, bucket=bucket_label, points=points)

    async def by_category(self, company_id: str, window: Window) -> AnalyticsByCategoryOut:
        since = datetime.now(UTC) - _window_delta(window)
        sql = text(
            """
            SELECT
                category,
                COUNT(*) AS events,
                COUNT(*) FILTER (WHERE decision <> 'APPROVE') AS flagged,
                COALESCE(SUM(amount) FILTER (WHERE decision <> 'APPROVE'), 0) AS flagged_spend
            FROM transactions
            WHERE company_id = :company_id AND scored_at >= :since
            GROUP BY category
            ORDER BY flagged_spend DESC
            """
        )
        async with get_session_factory()() as session:
            rows = (await session.execute(sql, {"company_id": company_id, "since": since})).all()

        items = [
            CategoryBreakdownItem(
                category=r.category,
                events=int(r.events or 0),
                flagged=int(r.flagged or 0),
                flagged_spend=Decimal(f"{float(r.flagged_spend or 0):.2f}"),
            )
            for r in rows
        ]
        return AnalyticsByCategoryOut(window=window, items=items)

    async def top_risk(
        self, company_id: str, entity: Literal["employee", "vendor"], window: Window
    ) -> AnalyticsTopRiskOut:
        since = datetime.now(UTC) - _window_delta(window)
        col = "employee_id" if entity == "employee" else "vendor_id"
        sql = text(
            f"""
            SELECT
                {col} AS entity_id,
                COUNT(*) AS flagged_count,
                COALESCE(SUM(amount), 0) AS flagged_spend,
                COALESCE(MAX(risk_score), 0) AS max_risk_score
            FROM transactions
            WHERE company_id = :company_id AND scored_at >= :since AND decision <> 'APPROVE'
            GROUP BY {col}
            ORDER BY flagged_count DESC, flagged_spend DESC
            LIMIT 10
            """
        )
        async with get_session_factory()() as session:
            rows = (await session.execute(sql, {"company_id": company_id, "since": since})).all()

        items = [
            TopRiskItem(
                id=str(r.entity_id),
                flagged_count=int(r.flagged_count or 0),
                flagged_spend=Decimal(f"{float(r.flagged_spend or 0):.2f}"),
                max_risk_score=round(float(r.max_risk_score or 0.0), 2),
            )
            for r in rows
        ]
        return AnalyticsTopRiskOut(entity=entity, window=window, items=items)

    async def system_stats(self, company_id: str) -> SystemStatsOut:
        settings = get_settings()
        events_per_sec: float | None = None
        scorer_replicas: int | None = None
        heartbeat_age_s: float | None = None
        p95_latency_ms: int | None = None
        consumer_lag: int | None = None
        review_threshold: float | None = None
        block_threshold: float | None = None
        stats_available = True
        lag_available = True

        # 1. Redis: events/sec counters & scorer heartbeats
        try:
            import redis

            rds = redis.Redis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1)
            now_sec = int(time.time())
            vals = rds.mget([f"eps:{now_sec - i}" for i in range(1, 11)])
            total_10s = sum(int(v) for v in vals if v is not None)
            events_per_sec = round(total_10s / 10.0, 1)

            hb_keys = list(rds.scan_iter(match="hb:scorer:*", count=50))
            scorer_replicas = len(hb_keys)
            if hb_keys:
                beats = [float(v) for v in rds.mget(hb_keys) if v is not None]
                if beats:
                    heartbeat_age_s = round(max(0.0, time.time() - max(beats)), 1)
        except Exception:
            stats_available = False

        # 2. Postgres: last 5-minute p95 scoring latency & company thresholds
        try:
            since = datetime.now(UTC) - timedelta(minutes=5)
            async with get_session_factory()() as session:
                lat_val = (
                    await session.execute(
                        text(
                            "SELECT percentile_cont(0.95) WITHIN GROUP (ORDER BY latency_ms) "
                            "FROM transactions WHERE company_id = :cid AND scored_at >= :since"
                        ),
                        {"cid": company_id, "since": since},
                    )
                ).scalar()
                if lat_val is not None:
                    p95_latency_ms = int(round(float(lat_val)))

                t_row = (
                    await session.execute(
                        text("SELECT review_threshold, block_threshold FROM company_settings WHERE company_id = :cid"),
                        {"cid": company_id},
                    )
                ).first()
                if t_row:
                    review_threshold = float(t_row.review_threshold)
                    block_threshold = float(t_row.block_threshold)
        except Exception:
            stats_available = False

        # 3. Kafka Admin API: consumer lag for scorer + pg groups
        try:
            from confluent_kafka import Consumer, ConsumerGroupTopicPartitions, TopicPartition
            from confluent_kafka.admin import AdminClient

            kafka_config: dict[str, Any] = {
                "bootstrap.servers": settings.kafka,
                "security.protocol": settings.kafka_security_protocol,
            }
            if settings.kafka_security_protocol.upper() != "PLAINTEXT":
                kafka_config.update(
                    {
                        "sasl.mechanism": settings.kafka_sasl_mechanism,
                        "sasl.username": settings.kafka_sasl_username,
                        "sasl.password": (
                            settings.kafka_sasl_password.get_secret_value()
                            if settings.kafka_sasl_password
                            else None
                        ),
                    }
                )
                if settings.kafka_ssl_ca_location:
                    kafka_config["ssl.ca.location"] = settings.kafka_ssl_ca_location
            admin = AdminClient(kafka_config)
            md = admin.list_topics(timeout=1.5)
            tps = [
                TopicPartition(topic, p_id)
                for topic in ("txn.raw", "txn.scored")
                if topic in md.topics
                for p_id in md.topics[topic].partitions
            ]
            if tps:
                total_lag = 0
                c = Consumer(
                    {
                        **kafka_config,
                        "group.id": "stats-probe",
                        "enable.auto.commit": False,
                    }
                )
                highs = {tp: c.get_watermark_offsets(tp, timeout=1.0)[1] for tp in tps}
                c.close()
                for group in ("scorer", "pg"):
                    topic_name = "txn.raw" if group == "scorer" else "txn.scored"
                    g_tps = [tp for tp in tps if tp.topic == topic_name]
                    if not g_tps:
                        continue
                    fut = admin.list_consumer_group_offsets([ConsumerGroupTopicPartitions(group, g_tps)])
                    res = fut[group].result(timeout=1.5)
                    for tp in res.topic_partitions:
                        if tp.offset >= 0 and tp in highs:
                            total_lag += max(0, highs[tp] - tp.offset)
                consumer_lag = total_lag
        except Exception:
            lag_available = False

        return SystemStatsOut(
            events_per_sec=events_per_sec,
            p95_latency_ms=p95_latency_ms,
            consumer_lag=consumer_lag,
            scorer_replicas=scorer_replicas,
            model_version="rules-only",
            review_threshold=review_threshold,
            block_threshold=block_threshold,
            heartbeat_age_s=heartbeat_age_s,
            stats_available=stats_available,
            lag_available=lag_available,
        )
