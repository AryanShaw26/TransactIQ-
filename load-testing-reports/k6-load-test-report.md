# TransactIQ k6 Performance & Load Test Report

## A. Executive summary

**Overall status: PASS WITH WARNINGS**

- k6 v2.4.0 installed and verified.
- Smoke, API read load, ingestion concurrency, ingestion arrival-rate,
  pipeline completion, and fraud-rule correctness tests executed.
- Smoke: 20/20 ingestion requests accepted; 0 custom ingestion failures.
- Ingestion concurrency: 11,526 requests at 25.60 HTTP RPS average, p95 80.94 ms,
  0% failure.
- Arrival-rate: 6,449 iterations accepted at 14.33 iterations/s, p95 65.36 ms,
  0 dropped iterations, 0% failure.
- Pipeline rerun: 30/30 submissions completed with rules-only terminal state,
  p50 595 ms, p95 832.6 ms, p99 unavailable directly from custom trend (k6 summary
  only reports p50/p95).
- Fraud verification: normal, R1, R3, and R5 scenarios each reached persisted,
  rules-only terminal state and 4 fraud scenarios were verified.
- Final Redpanda scorer and PostgreSQL-sink consumer lag: 0 on every partition.
- API transaction and alert read p95 values exceeded the provisional 500 ms target;
  dashboard p95 remained below 500 ms.
- Stress, spike, and soak tests were not run because explicit approval is required
  by the runbook.

The primary warning is endpoint read latency under 5–20 VU staged load.
The main bottleneck candidates are database-backed transaction/alert list queries
and gateway/API request handling, rather than ingestion.

## B. Test environment

- Git branch: `main`
- Git commit: `872cb40a8e8ec35415bd3ae09055fe6ee3243e3d`
- k6: `v2.4.0`
- OS: Windows 11 Home, version 10.0.26300
- CPU: 12th Gen Intel(R) Core(TM) i5-12450HX
- RAM: 15.71 GB
- Docker Compose target: local only
- API gateway: `http://localhost:8001`
- Ingestion service: `http://localhost:8000`
- Alembic head: `0007`
- Fraud scope: rules-only R1–R8; ML did not affect production decisions
- Dedicated test tenant prefix: `k6-load-k6-*`
- API keys and credentials: not recorded

Observed local services:

- API healthy
- Gateway running
- Ingestion healthy
- Redis healthy
- Redpanda healthy
- Scorer running
- PostgreSQL sink running and stable after recovery
- Web healthy
- Mailpit healthy
- Simulator healthy

## C. Test methodology

| Test | Profile |
|---|---|
| Smoke | 1 VU, 30 seconds, ~20 accepted ingestion requests |
| API load | 5 VUs/1 min, 10 VUs/2 min, 20 VUs/2 min, ramp down |
| Ingestion concurrency | 5 VUs/1 min, 10 VUs/2 min, 20 VUs/2 min, 30 VUs/2 min |
| Ingestion arrival-rate | 5, 10, 20, 30 iterations/s staged profiles |
| Pipeline completion | 30 unique transactions, 5 VUs, 40 bounded retrieval polls |
| Fraud correctness | Normal, R1, R3, R5 with isolated identities/invoices |

Payload profile:

- Valid UUID `txn_id`
- Synthetic employee/vendor IDs
- INR card transactions
- Normal amount `1234.50`
- R1 duplicate invoice `2500.00`
- R3 burst amounts `400–450`
- R5 cross-country travel amounts `3200/3800`

Provisional thresholds:

- HTTP failure rate `< 1%`
- p95 API request duration `< 500 ms`
- p99 API request duration `< 1,000 ms`
- Ingestion custom failure `< 1%`

## D. Results summary table

| Test | Planned load | Actual load | Duration | Requests/transactions | p50 ms | p95 ms | p99 ms | Error rate | Dropped iterations | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Smoke | 1 VU | 1 VU | 30 s | 20 accepted + 48 retrieval/health/login requests | 52.71 | 167.37 | 271.10 | 0% ingestion failure | 0 | PASS |
| API load | 5/10/20 VUs | 5/10/20 VUs | ~5.5 min | 7,003 HTTP requests | 218.58 overall | 571.90 overall | 891.51 overall | 0% custom endpoint failure | 0 | PASS WITH WARNING |
| Ingestion concurrency | 5/10/20/30 VUs | 5/10/20/30 VUs | ~7.5 min | 11,526 accepted | 28.99 | 80.94 | 134.78 | 0% | 0 | PASS |
| Ingestion arrival-rate | 5/10/20/30 iter/s | 5/10/20/30 iter/s | ~7.5 min | 6,449 accepted | 23.05 | 65.36 | 94.31 | 0% | 0 | PASS |
| Pipeline completion | 30 transactions | 30 transactions | 3.8 s test | 30/30 completed | 595 | 832.6 | N/A | 0 submission failures | 0 | PASS |
| Fraud rules | 11 submissions | 11 submissions | 8.1 s | 11 accepted, 4 verified | N/A | N/A | N/A | 0 ingestion failure | 0 | PASS |
| Stress | Awaiting approval | Not run | N/A | N/A | N/A | N/A | N/A | N/A | N/A | SKIPPED |
| Spike | Awaiting approval | Not run | N/A | N/A | N/A | N/A | N/A | N/A | N/A | SKIPPED |
| Soak | Awaiting approval | Not run | N/A | N/A | N/A | N/A | N/A | N/A | N/A | SKIPPED |

## E. Endpoint-level results

| Method/path | Requests | RPS | p50 ms | p95 ms | p99 ms | Error rate | Threshold |
|---|---:|---:|---:|---:|---:|---:|---|
| GET `/v1/transactions?limit=50` | 2,341 | ~7.1 | 250.15 | 618.62 | 1542.91 | 0 measured custom failure | Warning: p95/p99 above provisional targets |
| GET `/v1/alerts?status=OPEN&limit=50` | 2,332 | ~7.1 | 246.25 | 614.24 | 1075.90 | 0 measured custom failure | Warning: p95/p99 above provisional targets |
| GET `/v1/analytics/summary?window=24h` | 2,329 | ~7.1 | 168.62 | 396.17 | 620.31 | 0 measured custom failure | PASS provisional p95 |
| POST `/v1/transactions` (concurrency) | 11,526 | 25.60 | 28.99 | 80.94 | 134.78 | 0% | PASS |
| POST `/v1/transactions` (arrival) | 6,449 | 14.33 | 23.05 | 65.36 | 94.31 | 0% | PASS |

HTTP status distributions:

- Ingestion accepted: HTTP 202 for all 20/20, 11,526/11,526,
  6,449/6,449, 30/30 pipeline, and 11/11 fraud submissions.
- Unexpected 4xx/5xx ingestion responses: 0 measured.

## F. End-to-end pipeline results

First pipeline run:

- 30 transactions accepted.
- 30/30 timed out in the test script.
- Root cause: test cleanup deleted dedicated tenants before the PostgreSQL sink
  drained queued scored events, causing sink foreign-key violations and restarts.
- Scorer did process the transactions, but they could not be persisted.
- This result is retained as an infrastructure defect in the test run.

Rerun after recovery:

- Accepted: 30
- Completed: 30
- Completion percentage: 100%
- p50: 595 ms
- p95: 832.6 ms
- p99: not reported separately by k6 custom trend
- Timeout/missing: 0
- Decision distribution: normal/low-risk pipeline set; no rule corruption detected
- Scorer/sink lag after recovery: 0

The pipeline rerun demonstrates a successful persisted path for 30 local synthetic
transactions. It does not establish a sustained end-to-end production throughput
figure.

## G. Infrastructure observations

- No container restarts during the smoke, API load, or successful rerun.
- The PostgreSQL sink repeatedly restarted during the initial pipeline cleanup
  race due foreign-key violations; it recovered after synthetic tenant
  reconstruction and flushed 437 transactions/407 alerts.
- Host memory remained about 15.71 GB; Docker containers used low fractions of
  the available memory.
- Observed peak container memory:
  - API ~107 MB
  - Scorer ~138 MB
  - Redpanda ~336 MB
  - Redis ~16 MB
- Scorer and sink CPU remained low in spot samples.
- PostgreSQL connection/query observations: not collected beyond successful
  persistence; no connection-exhaustion measurement was available.
- Redis: healthy; no eviction or client-exhaustion failure observed.
- Redpanda final lag:
  - `txn.raw` scorer group: 0 on all partitions
  - `txn.scored` pg-sink group: 0 on all partitions
- Disk and host memory stop thresholds were not crossed.

## H. Correctness and data integrity

- Synthetic tenant IDs used only local dedicated `k6-load-k6-*` companies.
- All synthetic `k6-load-k6-*` companies were deleted after testing.
- Synthetic transaction and alert records cascade-deleted with their companies.
- Matching Redis tenant/API-key keys were removed.
- Pre-existing transaction/alert/company data was not intentionally modified.
- Tenant isolation was not a k6-specific weakness; the dedicated tenant scope was
  separate for every run.
- Normal transaction: rules-only, no rule hit.
- R1: duplicate invoice duplicate reached the expected R1 reason.
- R3: sixth rapid transaction reached the expected R3 reason.
- R5: second cross-country transaction reached the expected R5 reason.
- 4 fraud scenarios were retrieved and verified.
- No duplicate/alert anomalies were observed in the successful fraud and pipeline
  reruns.

## I. Bottlenecks and recommendations

1. **Database-backed read endpoints**
   - Evidence: transaction p95 618.62 ms, alert p95 614.24 ms at 20 VUs.
   - Component: PostgreSQL list queries/API provider.
   - Impact: Medium for interactive dashboards; potential user-facing latency
     before 20 VU sustained load.
   - Recommendation: inspect query plans, indexes, pagination, and cache behavior.
   - Priority: Medium.

2. **PostgreSQL sink cleanup ordering**
   - Evidence: `ForeignKeyViolation` for scored events after tenant deletion.
   - Component: test cleanup/pipeline lifecycle.
   - Impact: High in test cleanup and any production tenant-deletion ordering.
   - Recommendation: drain or revoke/retire tenant data before deletion and ensure
     the sink cannot encounter orphaned scored events.
   - Priority: High.

3. **Pipeline p95**
   - Evidence: rerun p95 832.6 ms in a 30-transaction local test.
   - Component: end-to-end broker/scoring/sink latency.
   - Impact: Medium; not sufficient to define a sustained SLO.
   - Recommendation: measure with separate stages and larger persistent samples.
   - Priority: Medium.

## J. Limitations and skipped tests

- Stress, spike, and soak tests were not run; explicit approval is required.
- Broker lag is measured, but sustained throughput was not measured across a
  separate broker-only benchmark.
- PostgreSQL active connection and Redis memory/eviction counters were spot
  checked, not continuously sampled.
- A first pipeline run is documented as failed infrastructure cleanup, not hidden.
- p99 for custom pipeline completion was not emitted by the k6 trend; no value was
  fabricated.
- ML/XGBoost/Isolation Forest were excluded.

## K. Final assessment

This run proves local HTTP acceptance and the rerun pipeline completion path:

- API ingestion acceptance remained 0% failed through 30 VU concurrency and
  30 iter/s arrival stages.
- Sustained 25.60 RPS HTTP acceptance was measured; this is not scoring throughput.
- A 30-transaction pipeline completed to persisted/rules-only terminal state.
- The final consumer lag was zero.
- The API read transaction/alert p95 exceeded the provisional 500 ms target at
  staged load, so further tuning should be considered.

The environment is not production-ready solely from this laptop load test.

## L. Reproduction instructions

Secrets must be supplied through the runner; never paste them into scripts or reports.

```powershell
.\tests\load\run-load-tests.ps1 -Test smoke
.\tests\load\run-load-tests.ps1 -Test api-load
.\tests\load\run-load-tests.ps1 -Test ingestion
.\tests\load\run-load-tests.ps1 -Test pipeline
.\tests\load\run-load-tests.ps1 -Test fraud-rules
.\tests\load\run-load-tests.ps1 -Test all-safe
```

Repository commit: `872cb40a8e8ec35415bd3ae09055fe6ee3243e3d`
