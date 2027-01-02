# TransactIQ — k6 Performance & Load Testing Runbook

## 1. Mission

Use an AI coding agent to implement, execute, analyse, and document a repeatable performance and load-testing suite for **TransactIQ**.

The agent must:
1. Inspect the repository and discover the real API contracts and local deployment configuration.
2. Create k6 scripts that match the actual application implementation.
3. Run tests in a safe, controlled sequence against the **local Docker Compose environment first**.
4. Measure API performance and the complete transaction-processing pipeline.
5. Preserve raw test outputs and generate a detailed Markdown report.
6. Make no application-behaviour changes while creating or running the tests, unless the user separately approves a specific fix.

The final deliverable is:

`load-testing-reports/k6-load-test-report.md`

The report must be reviewable later and must distinguish measured results from estimates, assumptions, and tests that could not be completed.

---

## 2. Project context

TransactIQ is a multi-tenant transaction monitoring and fraud-detection system. Its local architecture includes:

- React/Vite frontend
- FastAPI backend
- PostgreSQL as the system of record
- Redis for cache/deduplication/feature history
- Redpanda (Kafka-compatible) for event streaming
- Ingestion, scoring, and PostgreSQL sink workers
- Nginx gateway
- Mailpit and a transaction simulator in the local Docker Compose environment

The initial production decision path is **rules-only** (R1–R8). ML must remain disabled or shadow-only and must not influence production decisions as part of this test plan.

Previously completed local verification included:
- Backend pytest: 51 passed
- Frontend tests: 18 passed
- Playwright browser E2E: 11 passed
- Local integration scenarios for normal transactions, R1 duplicate invoice, R3 velocity burst, R5 impossible travel, idempotency, tenant isolation, DLQ handling, and persistence.

A previous benchmark reported approximately 22,849.45 events/sec for batch acceptance. Do **not** describe this as end-to-end scoring throughput. Re-measure the current system and clearly separate:
- HTTP request acceptance rate
- broker production/consumption rate
- scoring throughput
- PostgreSQL persistence rate
- end-to-end transaction completion rate and latency

These previous test results are context only; do not assume the current checkout or environment still matches them. Verify before testing.

---

## 3. Safety rules — mandatory

### 3.1 Environment restrictions

- Default target: **local Docker Compose only**.
- Do not target Vercel, Render, Neon, Upstash, or any other production/managed service unless the user explicitly authorises a separate deployed-environment test.
- Do not infer that a URL is safe because it looks like localhost. Resolve and print the final target host before running.
- Refuse to run if the target resolves to a public/production hostname and explicit user authorisation is absent.
- Do not run stress, spike, or soak tests against production.
- Do not run destructive database, volume, container-prune, or reset commands.
- Do not run `docker compose down -v`, `docker volume rm`, `DROP DATABASE`, broad `TRUNCATE`, or equivalent destructive cleanup.
- Do not alter fraud rules, thresholds, model settings, schemas, migrations, API contracts, or application business logic.
- Do not expose API keys, passwords, JWT secrets, database URLs, Redis URLs, Kafka credentials, or other secrets in logs or reports.
- Never commit secrets or raw environment files.

### 3.2 Test data and tenant isolation

- Use a dedicated test tenant and a dedicated test API key.
- Use synthetic transaction data only.
- Use globally unique transaction IDs per run, for example:
  `k6-<run_id>-<vu>-<iteration>-<random_suffix>`.
- Do not reuse existing business transaction IDs.
- Do not use real customer, employee, card, bank, or invoice information.
- Do not use a production tenant.
- Record the test tenant ID and run ID in the report, but do not record credentials.
- Do not delete pre-existing data. Clean up only records proven to belong to this test run, using a documented, narrowly scoped cleanup method.
- If a safe cleanup method cannot be established, leave test records in place and report that cleanup was not performed.
- Avoid deliberately generating high-volume R1/R3/R5 fraud patterns during the initial baseline tests. Run fraud-rule scenarios separately with controlled, low-volume inputs.

### 3.3 Load safety and stop conditions

Begin with low load and ramp gradually. Do not jump directly to the maximum planned load.

Immediately stop the current test if any of the following occurs:
- API or worker containers become unhealthy or repeatedly restart.
- PostgreSQL or Redis reports connection exhaustion or persistent errors.
- Kafka/Redpanda lag grows continuously and does not recover during a stage.
- Error rate exceeds 5% for 30 seconds.
- p95 latency exceeds 5 seconds for 30 seconds.
- Host memory exceeds 90%, or the machine becomes unstable.
- Disk space is critically low.
- Existing non-test data appears to be modified.
- Any tenant-isolation or data-integrity failure is detected.

The agent must record the stop reason and must not automatically increase load after a failed stage.

---

## 4. Phase 0 — inspect and establish a baseline

Before writing scripts, inspect the repository. At minimum, examine:

- `docker-compose.yml` and any Compose override files
- API route definitions and request/response schemas
- Authentication and API-key handling
- Transaction ingestion endpoint and response semantics
- Transaction and alert retrieval endpoints
- Health/readiness endpoints
- Worker configuration and Kafka topic names
- Redis and PostgreSQL configuration
- Existing test fixtures and synthetic transaction builders
- Existing E2E tests and reports
- Existing Makefile or test commands
- Render/Vercel deployment files only to understand architecture; do not use them as test targets

Do not guess endpoint paths, headers, payload fields, enum values, tenant setup, or response codes. Derive them from the actual source and tests.

### 4.1 Establish the local environment

1. Check the current Git branch and working tree.
2. Do not overwrite unrelated user changes.
3. Confirm Docker is running.
4. Inspect Compose service names and health status.
5. Start only the required local services using the repository's documented Compose command.
6. Confirm API health and database connectivity.
7. Confirm the API is configured for rules-only operation.
8. Confirm the test tenant and API key can be created safely.
9. Record baseline container CPU/memory, service health, database connection state, and broker consumer lag where available.

If local services cannot be started safely, stop and report the blocker rather than switching to production.

### 4.2 Record actual API contract

Create a short internal contract note at:

`tests/load/API_CONTRACT_NOTES.md`

Include:
- Base URL and whether traffic goes through Nginx or directly to FastAPI
- Exact ingestion endpoint and HTTP method
- Required headers and authentication method
- Valid request payload fields and types
- Expected success status and response structure
- Idempotency behaviour
- Relevant retrieval endpoint(s)
- How to identify the persisted/scored transaction
- Health/readiness endpoints
- Any request rate limits or payload-size limits found in code

Do not include secret values.

---

## 5. Phase 1 — install and verify k6

Check whether k6 is already installed.

On Windows, if needed:

```powershell
winget install k6 --source winget
```

Verify:

```powershell
k6 version
```

Use the official k6 documentation when necessary:
- https://grafana.com/docs/k6/latest/set-up/install-k6/
- https://grafana.com/docs/k6/latest/using-k6/
- https://grafana.com/docs/k6/latest/using-k6/thresholds/

Do not install unrelated monitoring stacks unless the user approves them. Prefer existing Docker and host monitoring first.

---

## 6. Phase 2 — create the test suite

Create this structure, adapting names only if the repository already has a suitable convention:

```text
tests/
└── load/
    ├── README.md
    ├── API_CONTRACT_NOTES.md
    ├── lib/
    │   ├── config.js
    │   ├── payloads.js
    │   └── checks.js
    ├── smoke.js
    ├── api-load.js
    ├── ingestion-arrival-rate.js
    ├── pipeline-completion.js
    ├── stress.js
    ├── spike.js
    ├── soak.js
    └── fraud-rules.js

load-testing-reports/
└── .gitkeep
```

The agent may consolidate helper files where sensible, but all scripts must be readable, documented, and reusable.

### 6.1 Shared configuration

Use environment variables; never hard-code credentials:

- `BASE_URL` — local base URL only by default
- `API_KEY` — dedicated test API key
- `TEST_TENANT_ID` — dedicated test tenant identifier, if needed
- `RUN_ID` — unique run identifier
- `K6_OUT_DIR` — directory for raw outputs, if used

Do not print secret environment variables. Scripts should fail early with a clear message if required variables are missing.

Use k6 `setup()` to validate configuration and, where appropriate, check health. Do not create a tenant or user repeatedly inside each VU iteration.

### 6.2 Payload generation

Build payloads from the real API schema. Use valid, synthetic, unique values.

Requirements:
- Unique transaction ID for every normal ingestion request.
- Stable, valid merchant/category/currency values taken from the repository's fixtures or schemas.
- Correct tenant/API-key association.
- Valid timestamps and required identifiers.
- Avoid accidental R1 duplicate-invoice triggers in baseline tests.
- Avoid accidental R3 velocity triggers unless the test explicitly targets that rule.
- Do not generate impossible-travel patterns except in the dedicated low-volume fraud-rule test.
- Keep payload sizes representative and record the chosen profile.

### 6.3 Common metrics

Use k6 built-in metrics and add custom metrics where useful:

- `http_req_duration`
- `http_req_failed`
- `http_reqs`
- `iterations`
- `vus`
- `checks`
- Custom `ingest_accepted`
- Custom `ingest_rejected`
- Custom `ingest_unexpected`
- Custom `pipeline_completion_time`
- Custom `pipeline_completed`
- Custom `pipeline_timeout`
- Custom `scoring_decision` counts where response or retrieval data supports them

Use `Trend`, `Counter`, and `Rate` from `k6/metrics` as appropriate.

Avoid reporting an HTTP 202 acceptance as a completed/scored transaction. The custom end-to-end completion metric must only be marked complete after the transaction is confirmed through the real supported retrieval or persistence path.

### 6.4 Thresholds

Start with these **provisional test gates** and label them as initial targets, not existing production SLOs:

- HTTP failure rate: `< 1%`
- p95 API request duration: `< 500 ms`
- p99 API request duration: `< 1,000 ms`
- Unexpected response rate: `< 1%`
- Pipeline completion: 99% of submitted test transactions should reach the expected terminal state within the chosen timeout, provided the test's sample size and environment are sufficient.

Do not hide failed thresholds. If a threshold is inappropriate for the measured endpoint, explain why and propose a revised target in the report rather than silently changing it.

For health checks, use separate thresholds and do not mix health endpoint traffic into transaction-ingestion latency statistics.

---

## 7. Phase 3 — execute tests in this order

Run each test separately. Save raw output for each run. Do not proceed to the next stage if the previous stage triggers a safety stop or reveals data-integrity problems.

### Test 1 — Smoke test

**Purpose:** Verify that the test setup, authentication, endpoint, and payload are valid.

Suggested profile:
- 1 virtual user
- 1 minute
- Low request frequency
- Approximately 10–30 requests, depending on the actual script iteration pacing

Checks:
- Health endpoint responds as expected.
- Authentication succeeds.
- Ingestion returns the documented success response.
- No unexpected 4xx/5xx responses.
- A small sample of submitted transactions can be found and reaches the expected state.

Do not proceed until smoke test passes.

### Test 2 — Individual API load test

Test supported read endpoints separately, such as:
- Health/readiness (separate diagnostic only)
- Transaction retrieval/search
- Alert retrieval
- Dashboard summary/statistics
- Other frequently used read endpoints discovered in the source

Suggested profile per endpoint:
- 5 VUs for 1 minute
- 10 VUs for 2 minutes
- 20 VUs for 2 minutes

Use valid authenticated requests and realistic query parameters. Avoid broad unbounded database queries unless the endpoint is designed for them.

Report latency and error rate per endpoint. Do not combine all endpoints into one latency metric.

### Test 3 — Ingestion load test (concurrency model)

**Purpose:** Measure API behaviour as concurrent clients increase.

Suggested ramp:
- 5 VUs for 1 minute
- 10 VUs for 2 minutes
- 20 VUs for 2 minutes
- 30 VUs for 2 minutes
- Ramp down to 0

Use unique transaction IDs. Record accepted requests, unexpected statuses, request latency, RPS, and errors.

This measures client concurrency and API response performance. It does not by itself establish a fixed transaction arrival rate.

### Test 4 — Ingestion arrival-rate test

**Purpose:** Measure a controlled arrival rate independent of response time.

Use k6's `ramping-arrival-rate` executor, with conservative initial stages such as:
- 5 iterations/second for 1 minute
- 10 iterations/second for 2 minutes
- 20 iterations/second for 2 minutes
- 30 iterations/second for 2 minutes
- Ramp down

Set `preAllocatedVUs` and `maxVUs` conservatively based on the local machine. Monitor dropped iterations. A dropped iteration means k6 could not start an iteration at the requested rate; report it and do not treat the target rate as achieved throughput.

If the local system is healthy and the previous stage passes, the user may approve higher rates. Do not automatically escalate beyond the initial profile.

### Test 5 — End-to-end pipeline completion

**Purpose:** Measure the full path from submission through broker, scoring, and PostgreSQL persistence.

This test must use actual supported application behaviour. Do not invent an internal worker API or infer completion from an HTTP 202 response.

Implementation:
1. Generate a bounded batch of unique synthetic transactions.
2. Record submission time and transaction IDs.
3. Poll the supported transaction retrieval endpoint or query an approved test-only verification interface.
4. Confirm each transaction reaches its expected terminal state and is persisted.
5. Record time from successful submission to terminal-state visibility.
6. Stop polling at a documented timeout.
7. Report completed, timed out, missing, and unexpected-state counts.

Use bounded polling with backoff; do not create a second load test against the retrieval endpoint by polling every transaction continuously at high frequency. Batch or group retrieval if the API supports it.

Report:
- Accepted transaction count
- Completed/scored transaction count
- Completion percentage
- End-to-end p50/p95/p99 latency
- Timeout/missing count
- Scoring decision distribution
- Any broker lag observed during the run

If no safe, supported way to verify completion exists, report that end-to-end testing is blocked and specify what verification capability is missing. Do not claim end-to-end throughput.

### Test 6 — Fraud-rule correctness under controlled load

Run a small, isolated set of known synthetic scenarios based on the repository's existing test fixtures and documented rule behaviour:
- Normal transaction → expected normal decision
- R1 duplicate invoice → expected R1 behaviour
- R3 velocity burst → expected R3 behaviour
- R5 impossible travel → expected R5 behaviour

Keep volume low. Verify decisions and rule identifiers through the real application response or retrieval path. Do not change rule weights or thresholds.

Do not run all fraud scenarios concurrently in a way that makes one rule contaminate another. Use isolated synthetic identities and invoices per scenario.

### Test 7 — Stress test

Only after smoke, normal load, and arrival-rate tests pass.

Suggested gradual profile:
- 10 VUs for 1 minute
- 20 VUs for 2 minutes
- 30 VUs for 2 minutes
- 40 VUs for 2 minutes
- Stop or hold at the last stable stage

Do not increase beyond 40 VUs without reviewing resource usage and explicitly approving the next step. The purpose is to identify degradation, not to crash the laptop.

Record the first stage where latency, error rate, dropped iterations, queue lag, or resource usage becomes unacceptable.

### Test 8 — Spike test

Only after the stress test is stable.

Suggested profile:
- 5 VUs baseline for 1 minute
- Sudden increase to 30 VUs for 30 seconds
- Return to 5 VUs for 2 minutes

Observe:
- Error rate during the spike
- p95/p99 latency
- Worker health and restarts
- Broker lag and recovery
- PostgreSQL/Redis errors
- Time required to return to baseline

### Test 9 — Soak test

Only after earlier tests pass and the machine has adequate free resources.

Suggested initial profile:
- 10 VUs
- 15 minutes for the first soak run

If stable, a longer 30–60 minute run can be separately approved. Do not automatically run a long soak test.

Observe gradual latency increases, memory growth, connection leaks, queue accumulation, worker restarts, and persistence failures.

---

## 8. Monitoring during tests

Capture system state before, during, and after each test.

### Docker

Use non-destructive inspection commands, for example:

```powershell
docker compose ps
docker stats --no-stream
docker compose logs --since=10m
```

For longer tests, capture periodic resource samples. Do not dump unlimited logs into the report; preserve relevant excerpts and redact secrets.

### PostgreSQL

Use read-only monitoring queries where permissions permit:
- Active connections
- Waiting/idle connections
- Long-running queries
- Database size before and after
- Test-run transaction counts
- Database errors

Do not run intrusive query plans or expensive full-table scans during load.

### Redis

Observe:
- Connected clients
- Memory usage
- Evictions
- Command errors/latency where available

### Redpanda/Kafka

Observe:
- Topic message production
- Consumer-group lag
- Consumer throughput
- DLQ count
- Broker health

Use the actual local broker tools and topic names discovered from the Compose configuration. Do not assume topic names from documentation if the checkout differs.

### Application workers

Observe:
- API, ingest, scorer, and sink health
- Restart count
- CPU and memory
- Worker logs
- Scoring and persistence errors

If any monitoring metric is unavailable, mark it as **not measured** rather than estimating it.

---

## 9. Running and preserving test outputs

Create a unique run folder for every execution:

```text
load-testing-reports/
└── runs/
    └── YYYYMMDD-HHMMSS-run-id/
        ├── smoke.json
        ├── api-load.json
        ├── ingestion-load.json
        ├── arrival-rate.json
        ├── pipeline-completion.json
        ├── fraud-rules.json
        ├── stress.json
        ├── spike.json
        ├── soak.json
        ├── environment-before.txt
        ├── environment-after.txt
        ├── relevant-logs-redacted.txt
        └── run-metadata.json
```

Only include files for tests actually run. Do not create fake/empty result files for skipped tests.

Use k6's JSON output option, for example:

```powershell
k6 run --out json=load-testing-reports/runs/<run-id>/smoke.json tests/load/smoke.js
```

Use a PowerShell wrapper or documented commands to pass secrets as environment variables without printing them. Do not place API keys directly in command history, scripts, or reports. If the local shell cannot safely protect a secret, use a temporary environment variable and clear it after the run.

Each run's metadata should record:
- Run ID and timestamp with timezone
- Git commit hash and branch
- k6 version
- OS and machine resource summary
- Docker Compose service versions/images
- Target host (no credentials)
- Test tenant identifier
- Test script and configuration
- Planned and actual load profile
- Whether the test completed or was stopped early

---

## 10. Required final report

After tests finish, generate:

`load-testing-reports/k6-load-test-report.md`

The report must include these sections:

### A. Executive summary
- Overall status: PASS / PASS WITH WARNINGS / FAIL / INCOMPLETE
- Tests completed and skipped
- Key performance findings
- Most important bottleneck
- Whether the tested environment was local or explicitly authorised deployed staging

### B. Test environment
- Git branch and commit
- k6 version
- Machine specifications
- Docker services and health
- API target host
- Rules-only/ML mode
- Test tenant identifier (no secrets)
- Relevant configuration and limitations

### C. Test methodology
- Smoke, API load, concurrency, arrival-rate, pipeline, fraud correctness, stress, spike, and soak profiles
- VUs or arrival rate
- Duration
- Payload profile
- Thresholds
- Any deviations from this runbook

### D. Results summary table

Include one row per test:

| Test | Planned load | Actual load | Duration | Requests/transactions | p50 | p95 | p99 | Error rate | Dropped iterations | Status |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|

Use `N/A` for metrics that do not apply or were not measured. Never invent values.

### E. Endpoint-level results
For every endpoint tested:
- Method and path
- Request count
- RPS
- p50/p95/p99 latency
- HTTP status distribution
- Error rate
- Threshold result

### F. End-to-end pipeline results
- Transactions submitted
- Transactions accepted
- Transactions scored/persisted
- Completion percentage
- p50/p95/p99 end-to-end latency
- Timeouts/missing transactions
- Scoring decision distribution
- Broker lag and recovery
- Any DLQ events

### G. Infrastructure observations
- API/worker CPU and memory
- Container restarts
- PostgreSQL connection and query observations
- Redis observations
- Kafka/Redpanda lag and throughput
- Resource saturation
- Missing monitoring data

### H. Correctness and data integrity
- Tenant isolation observations
- Idempotency observations
- Fraud-rule correctness
- Unexpected duplicates or missing transactions
- DLQ observations
- Cleanup performed and exact scope
- Confirmation that pre-existing data was not intentionally changed

### I. Bottlenecks and recommendations
For each bottleneck:
- Evidence
- Affected component
- Impact
- Suggested investigation or remediation
- Priority: Critical / High / Medium / Low

Do not make code changes as part of the report-generation task. Recommendations must be separate from implementation.

### J. Limitations and skipped tests
Clearly identify tests not run, unavailable metrics, unsupported verification paths, and environmental constraints.

### K. Final assessment
State what the measurements do and do not prove. Specifically distinguish:
- API acceptance capacity
- Sustained scoring throughput
- End-to-end persisted transaction throughput

Do not call the application production-ready based only on local load tests.

### L. Reproduction instructions
Include exact commands with placeholders for secrets, test profiles, and the commit hash. Do not include actual secret values.

---

## 11. Report interpretation rules

- p95 means 95% of measured requests completed at or below that duration.
- RPS is HTTP requests per second; it is not automatically transaction scoring throughput.
- HTTP 202 means accepted for processing only if that is the actual API contract; it does not prove scoring/persistence.
- A high request rate with growing Kafka lag is not sustainable end-to-end throughput.
- A successful k6 run does not prove tenant isolation or fraud correctness unless those checks were explicitly performed.
- A test that stopped early is **INCOMPLETE** or **FAIL**, not PASS.
- A test with dropped iterations must report both the configured arrival rate and the achieved rate.
- If the test generator (k6 process or host) becomes the bottleneck, call that out.
- Do not extrapolate local laptop results directly to Render/Neon/Upstash production capacity.

---

## 12. Suggested command interface

Create a `tests/load/README.md` with exact commands supported by the implementation. Prefer a PowerShell runner such as:

```powershell
.\tests\load\run-load-tests.ps1 -Test smoke
.\tests\load\run-load-tests.ps1 -Test api-load
.\tests\load\run-load-tests.ps1 -Test ingestion
.\tests\load\run-load-tests.ps1 -Test pipeline
.\tests\load\run-load-tests.ps1 -Test fraud-rules
.\tests\load\run-load-tests.ps1 -Test stress
.\tests\load\run-load-tests.ps1 -Test spike
.\tests\load\run-load-tests.ps1 -Test soak
.\tests\load\run-load-tests.ps1 -Test all-safe
```

These are desired examples, not pre-existing commands. Implement the runner only if it can safely pass environment variables, create run folders, capture outputs, and enforce the local-target guard. `all-safe` must exclude stress, spike, and soak unless the user explicitly opts in.

If a runner is not appropriate, document the exact `k6 run` commands instead.

---

## 13. AI agent execution instructions

The agent must work in this sequence:

1. **Inspect** the repository and current environment. Do not modify anything yet.
2. **Summarise** the actual API contract and proposed test target. Confirm the target is local.
3. **Implement** the k6 suite and documentation using the actual contracts.
4. **Review** every script for valid schema, authentication, unique IDs, safe rates, and no secret leakage.
5. **Run** the smoke test.
6. If smoke passes, run the API and low-rate ingestion tests.
7. Run the pipeline-completion test only after confirming a safe verification path.
8. Run the fraud-rule correctness test with isolated low-volume scenarios.
9. Ask for explicit approval before stress, spike, or soak tests. If the agent cannot ask interactively, skip these tests and mark them as awaiting approval.
10. Capture raw outputs and infrastructure observations.
11. Generate the final Markdown report with measured values only.
12. Review the report for secrets, unsupported claims, missing metrics, and inconsistent totals.
13. Run `git diff --check` and report all changed files.
14. Do not commit or push changes unless explicitly requested.

### Agent must not

- Guess API endpoints or request schemas.
- Treat HTTP acceptance as scoring completion.
- fabricate performance numbers or test results.
- silently relax thresholds to make a test pass.
- increase load automatically after a failure.
- use production infrastructure without explicit approval.
- change application code, fraud rules, thresholds, database schema, or ML configuration.
- delete data outside the dedicated test run.
- claim production readiness based on local testing.

---

## 14. Completion checklist

The task is complete only when:

- [ ] Actual API contracts were inspected and documented.
- [ ] Local-only target guard is implemented.
- [ ] k6 installation/version is recorded.
- [ ] Smoke test was executed.
- [ ] API load test was executed or a blocker was documented.
- [ ] Ingestion concurrency test was executed or a blocker was documented.
- [ ] Arrival-rate test was executed or a blocker was documented.
- [ ] End-to-end pipeline test was executed or a missing verification path was documented.
- [ ] Fraud-rule correctness test was executed or a blocker was documented.
- [ ] Stress/spike/soak tests were run only with explicit approval, or marked awaiting approval.
- [ ] Raw k6 outputs were saved.
- [ ] Environment observations were captured.
- [ ] Final report exists at `load-testing-reports/k6-load-test-report.md`.
- [ ] Report contains measured results, limitations, bottlenecks, and reproduction steps.
- [ ] No secrets were written to files or logs.
- [ ] No production systems or pre-existing data were harmed.
- [ ] No application behaviour was changed.

**Final response from the agent:** provide a concise summary of tests run, PASS/FAIL/INCOMPLETE status, key measured results, changed files, report path, and any tests awaiting approval. Do not merely say that the scripts were created; report actual execution results.
