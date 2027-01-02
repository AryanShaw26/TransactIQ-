# TransactIQ --- Local Pytest Testing Instructions

## Objective

Perform a comprehensive, evidence-based pytest test pass of the
**locally running TransactIQ application** using Docker Compose.

At this stage, **only the rule-based fraud detection system is in
scope**. XGBoost, Isolation Forest, model training, model fusion, and ML
shadow-score behavior are out of scope. Do not require ML datasets or
model files for a passing rules-only test.

Docker Engine is already running in the background.

## 1. Safety and execution rules

1.  Work only against the local development/test environment. Never test
    Render, Neon production, or another external production environment.
2.  Inspect the repository, current Git branch/commit, Compose files,
    environment examples, migrations, API routes, schemas, rule
    configuration, and existing tests before executing tests.
3.  Discover actual service names, ports, commands, and endpoints. Do
    not invent them.
4.  Never expose credentials, tokens, passwords, private keys, or
    complete connection strings in logs or the report.
5.  Do not run destructive commands such as `docker compose down -v`,
    volume deletion, database resets, truncations, or migration
    downgrades.
6.  Do not change application logic, fraud rules, thresholds, schemas,
    or API contracts just to make tests pass.
7.  Use synthetic transactions and test tenants only. Preserve existing
    local data.
8.  Clean up only records created by the test run, and only when safe.
    If cleanup cannot be guaranteed, leave identifiable test records and
    report them.
9.  Do not claim a test passed unless it was actually executed and its
    result captured.
10. If a defect is found, document evidence and root cause. Do not
    silently patch it unless explicitly authorized.

## 2. Inspect the repository and environment

Before testing, identify:

-   Repository root, Git branch, and commit.
-   Compose file and actual service names.
-   API, ingestion, scorer, PostgreSQL sink, PostgreSQL, Redis,
    Kafka-compatible broker, and frontend services, if present.
-   Health checks, exposed ports, dependencies, and startup commands.
-   Pytest configuration and dependency files.
-   Existing test directories and markers.
-   Alembic migration head.
-   Actual rule configuration and implementation (including
    `services/scorer/rules.yaml`, if present).
-   Actual API routes, schemas, authentication, and tenant-handling
    logic.

Do not assume documentation matches implementation. Where they differ,
record the discrepancy and use current code/configuration as the test
oracle unless the repository explicitly says otherwise.

## 3. Start and verify Docker Compose

Use the repository's documented Compose command. If none is documented,
determine the correct command from the Compose file.

Typical commands, only if applicable:

``` bash
docker compose config --quiet
docker compose ps
docker compose up -d
docker compose ps
docker compose logs --tail=100
```

Verify that required containers are healthy and stable; PostgreSQL
accepts connections; Redis is reachable; the local Kafka-compatible
broker is reachable; required topics exist or are created by the
documented startup process; API and worker health checks pass; and
migrations are at the expected head.

If a service cannot start, capture the relevant redacted error and stop
dependent tests until the issue is understood. Never dump environment
variables.

## 4. Run pytest in stages

Use the repository's existing virtual environment or the appropriate
container. Do not arbitrarily upgrade dependencies.

### Stage A --- Test collection and baseline

Inspect the test configuration, then run the appropriate commands, for
example:

``` bash
pytest --collect-only -q
pytest -q
```

Record collected, passed, failed, skipped, and xfailed counts, warnings,
and duration.

### Stage B --- Unit tests

Test the rule engine and supporting logic:

-   Each implemented/enabled rule.
-   Rule activation/deactivation, if supported.
-   Configured rule weights and score aggregation.
-   Review/block thresholds.
-   Reason codes and human-readable explanations.
-   Missing, malformed, null, and boundary values.
-   Timestamp/timezone handling.
-   Feature extraction and validation.
-   Duplicate detection and velocity calculations.
-   Deterministic output for identical inputs.

Test R1--R8 only according to actual code and configuration. Read the
conditions first. For every threshold, test values below, at, and above
the boundary where practical. Do not invent rule semantics.

### Stage C --- API and authentication tests

Use the real local API and the project's existing test framework (for
example, FastAPI TestClient or HTTPX).

Cover actual implemented endpoints for:

-   Health/readiness.
-   Valid and invalid payloads.
-   Required fields, types, and schema validation.
-   Authentication and authorization.
-   Missing, invalid, or expired credentials, where supported.
-   API-key authentication, if implemented.
-   Correct HTTP status codes and response schemas.
-   Transaction submission and retrieval.
-   Alert retrieval/filtering, if implemented.
-   Pagination and query validation.
-   Safe error responses that do not expose secrets or stack traces.

Discover endpoint paths from the code. Do not invent endpoints.

### Stage D --- Rule-based fraud integration tests

Verify the real local transaction flow:

1.  Submit a synthetic transaction through the documented ingestion/API
    entry point.
2.  Verify acceptance and processing.
3.  Verify rule evaluation.
4.  Verify decision, risk score, triggered rules, and reasons.
5.  Verify persistence.
6.  Retrieve the result through the relevant API.
7.  Confirm retrieved data matches the persisted result.

Include: - A normal transaction expected to be approved. - An R1
duplicate invoice scenario. - A velocity scenario using the actual
configured rule conditions. - An R5 impossible-travel scenario, if
implemented and its history can be prepared. - Representative positive
and negative scenarios for other enabled rules. - A transaction that
triggers no rule. - A multi-rule scenario, if supported.

Use actual rule conditions and configuration to build test inputs. Do
not assume suspicious-looking data must trigger a rule.

### Stage E --- Persistence and event pipeline

Where local Compose includes PostgreSQL, Redis, and a Kafka-compatible
broker, test:

-   Transaction persistence.
-   Correct tenant association.
-   Redis feature/history updates.
-   Event publication and consumption.
-   Idempotency and replay.
-   Duplicate event handling.
-   Out-of-order events.
-   Retry behavior, if implemented.
-   Dead-letter handling for malformed/unprocessable events.
-   PostgreSQL upsert/revision protections, if implemented.
-   Duplicate alert prevention.
-   Safe recovery/restart behavior, where practical.

For asynchronous processing, use bounded polling with explicit timeouts,
not arbitrary long sleeps.

If a broker or worker is absent, mark dependent checks blocked/not
applicable and explain why. Mocked tests must not be reported as
end-to-end integration tests.

### Stage F --- Tenant isolation and security

Use at least two synthetic tenants with separate users or API
credentials.

Verify: - Tenant A cannot retrieve Tenant B's transactions or alerts. -
Tenant A cannot access Tenant B's protected resources/API keys. -
Client-supplied tenant identifiers cannot bypass authorization. -
Database queries and persistence are tenant-scoped. - Cross-tenant
requests return the status required by the existing API contract (such
as 404 or 403). - Authentication failures do not disclose sensitive
information.

### Stage G --- Full regression

After focused tests, rerun the complete suite:

``` bash
pytest -q
```

Also run repository-defined backend test commands/markers where
applicable. Record exact commands and results.

## 5. Rule-based scope and important safeguards

The current application scope is rules-only. Verify:

-   R1--R8 are loaded from their configured source, where
    implemented/enabled.
-   Rule weights come from configuration where designed to do so.
-   Configured review/block thresholds are applied.
-   R1 duplicate-invoice behavior, including any score floor, matches
    actual code/configuration.
-   Triggered rule IDs and reasons are consistent in API and persisted
    results.
-   No-trigger transactions receive the expected low-risk/approve
    outcome.
-   Multiple triggered rules are combined according to current
    implementation.
-   Missing feature data is handled safely.
-   Out-of-order events do not create false triggers.
-   Tenant history is isolated.

Previous documentation and implementation may differ on some rule
weights, thresholds, and conditions. Do not silently reconcile them.
Report each discrepancy with the documented value, code/config value,
observed behavior, and whether it requires a product decision or blocks
testing.

## 6. ML exclusions

Do not train or evaluate XGBoost or Isolation Forest. Do not download
public datasets, retrain models, tune ML thresholds, or implement score
fusion.

If ML code exists but is disabled, report it as out of scope. Verify
that missing ML artifacts do not prevent the rules-only application from
starting and that ML does not alter rules-only production decisions.

## 7. Test data and cleanup

-   Use synthetic, uniquely identifiable test records.
-   Prefer a dedicated test tenant if supported.
-   Record IDs created by the test run.
-   Never truncate shared tables or delete pre-existing records.
-   Capture relevant before/after row counts where safe.
-   Do not include personal data or credentials in the report.

## 8. Failure handling

For each failure:

1.  Record test name and exact command.
2.  Capture the relevant traceback/assertion with secrets and personal
    data redacted.
3.  Classify it as application defect, test defect,
    environment/configuration issue, dependency/service issue, or
    specification discrepancy.
4.  Explain the likely root cause using code/log evidence.
5.  State whether it blocks local verification.
6.  Recommend the smallest safe next action.

Do not suppress failures, weaken assertions, or skip tests merely to
obtain a green result.

## 9. Required deliverable

Create `pytest_report.md` in the repository root with:

1.  Executive summary: PASS / PASS WITH BLOCKERS / FAIL.
2.  Environment details: commit, Compose file, services, local endpoints
    (no secrets).
3.  Exact commands executed and working directory.
4.  Test counts: collected, passed, failed, skipped, xfailed, warnings,
    duration.
5.  Results by area: unit, rules, API, persistence, event pipeline,
    tenant isolation, security.
6.  Rule-by-rule results for R1--R8, including actual tested conditions
    and outcomes.
7.  Integration evidence: synthetic transaction IDs, decisions, scores,
    triggered rules, persistence, and retrieval.
8.  Failures and evidence/root causes.
9.  Documentation/code discrepancies.
10. Cleanup status and any test records left behind.
11. Unverified or blocked areas and reasons.
12. Final local rules-only readiness assessment and remaining work
    before production testing.

Do not include credentials or full connection strings.

## 10. Completion criteria

Report **PASS** only if required Docker services are healthy, migrations
are at the expected head, existing pytest tests pass, enabled rules and
important boundaries are tested, real local API contracts are verified,
integrated transaction processing/persistence/retrieval work, and
idempotency and tenant isolation pass.

Report **PASS WITH BLOCKERS** if the core tested path works but an
important integration cannot be verified because of an unavailable
dependency or environment limitation.

Report **FAIL** if a critical local path is broken or a material
correctness/security defect is found.

Do not claim full end-to-end verification if only unit tests or mocked
tests ran.

At completion, provide a concise terminal summary and point to
`pytest_report.md`. Do not deploy anything or modify production
infrastructure.
