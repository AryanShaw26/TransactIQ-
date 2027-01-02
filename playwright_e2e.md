# TransactIQ --- Full-Stack Playwright + Pytest E2E Testing Instructions

## Objective

Build and execute a reliable automated end-to-end test suite for the
**local TransactIQ application**. Tests must exercise real browser
journeys through the frontend and verify the corresponding backend
behavior and persisted results.

The currently implemented fraud detection scope is **rules-only
(R1--R8)**. Do not require XGBoost, Isolation Forest, model training,
model fusion, or ML datasets.

The local Docker Engine is running. The local Compose stack and API
pytest suite have already passed: - Backend pytest: 51 passed on host
and in the API container. - Rules-only live integration verifier: 13/13
passed. - API health: HTTP 200. - Frontend local URL previously
observed: `http://localhost:5173`. - API gateway previously observed:
`http://localhost:8001`. - Ingestion service previously observed:
`http://localhost:8000`.

Re-check current configuration and actual ports before using these
values.

The goal is to verify the complete user journey from browser interaction
to backend processing, persistence, and frontend display.

------------------------------------------------------------------------

## 1. Mandatory safety rules

1.  Test only the local development/test environment. Do not access
    Render, production Neon, or any other production environment.
2.  Inspect the current repository, Git state, Compose configuration,
    frontend package scripts, routes, API clients, backend endpoints,
    schemas, and existing tests before making changes.
3.  Never expose credentials, JWTs, cookies, API keys, passwords,
    private keys, or complete connection strings in logs, screenshots,
    traces, videos, reports, or terminal output.
4.  Do not use real customer, payment, or personal data. Use synthetic
    test tenants, users, and transactions.
5.  Do not reset, truncate, or delete existing databases or Docker
    volumes. Never run `docker compose down -v`.
6.  Do not modify fraud rules, rule weights, risk thresholds, scoring
    behavior, API contracts, database schema, or migrations to make
    tests pass.
7.  Do not silently change application behavior. If a product defect is
    discovered, capture evidence and report it. Make a fix only if
    explicitly authorized.
8.  Do not weaken assertions, skip failing tests, or mark tests xfail
    merely to obtain a green result.
9.  Do not rely only on mocked API responses. Critical end-to-end
    journeys must use the real local frontend and backend.
10. Use isolated test data and unique identifiers. Clean up only
    test-created data through a safe, supported mechanism.
11. Do not commit or push changes.
12. Never claim a journey passed unless it was actually executed in a
    browser and the backend/persistence assertions were verified.

------------------------------------------------------------------------

## 2. Inspect the application before designing tests

Inspect:

### Frontend

-   `package.json` and lockfile.
-   Frontend test scripts and current Vitest tests.
-   Vite configuration.
-   Router and route guards.
-   Authentication/session handling.
-   API client/base URL configuration.
-   Registration, login, dashboard, transaction, alert, settings, and
    logout pages.
-   Existing component selectors, accessible labels, and test IDs.
-   Form validation and error handling.
-   Current frontend environment variables (do not print secret values).

### Backend

-   Actual API route definitions and request/response schemas.
-   Authentication, JWT and cookie configuration.
-   Tenant membership and authorization logic.
-   Transaction ingestion and retrieval endpoints.
-   Alert endpoints and dashboard statistics endpoints.
-   API-key creation/use if relevant to the UI.
-   Rules-only scoring flow.
-   PostgreSQL persistence and transaction identifiers.
-   Existing pytest fixtures and safe test-data cleanup helpers.

### Local infrastructure

-   Docker Compose services, ports, health checks and dependencies.
-   Current state of API, gateway, ingestion, scorer, PostgreSQL sink,
    PostgreSQL, Redis, Redpanda, web and simulator, if present.
-   Alembic migration head.
-   Current frontend and API health.

Discover actual route names and payloads from code. Do not invent
endpoint paths or UI behavior.

------------------------------------------------------------------------

## 3. Choose and configure the browser test stack

Use: - Playwright for browser automation. - Pytest as the test runner. -
Playwright's Python package and browser binaries, unless the repository
already has a suitable Playwright setup. - HTTPX or Playwright
APIRequestContext for supplementary direct API assertions. - Existing
database access/test utilities for persistence verification.

Before installing anything: 1. Check whether Playwright is already
installed. 2. Check Python and Node versions and the project's
dependency conventions. 3. Check whether the project uses npm, pnpm, or
yarn. 4. Prefer pinned compatible dependency versions. 5. Do not upgrade
unrelated dependencies.

If Playwright is absent, add only the minimum required development/test
dependencies to the appropriate dependency file and lockfile. Document
the changes.

Create or extend an appropriate test layout, for example:

``` text
services/api/tests/e2e/
  conftest.py
  test_auth_journeys.py
  test_dashboard_journeys.py
  test_transaction_journeys.py
  test_fraud_alert_journeys.py
  test_tenant_isolation_journeys.py
  test_error_handling_journeys.py
```

The exact location may differ if a repository-wide E2E test directory is
more suitable.

Add a documented command for running E2E tests separately from the
existing unit suite. Do not make ordinary unit tests depend on a browser
installation unless that is already the repository convention.

------------------------------------------------------------------------

## 4. Test environment and fixtures

Create safe fixtures for:

-   Starting/reusing the local Compose stack.
-   Verifying frontend and API readiness.
-   Launching a browser.
-   Creating a fresh browser context per test or user.
-   Creating synthetic test users and tenants using supported local
    registration/API flows.
-   Authenticating through the actual UI where the journey requires it.
-   Generating unique synthetic transaction identifiers and invoice
    references.
-   Tracking created users, tenants, API keys, transactions, and alerts.
-   Cleaning up only test-created records after each test or test run.

Do not hard-code credentials from `.env` into test files. Use dedicated
test-only environment variables or generated fixture credentials. Do not
print their values.

Use explicit waits and bounded timeouts. Avoid arbitrary long `sleep()`
calls.

If account registration requires email verification, inspect the local
Mailpit/MailHog/test-mail setup and use the actual local development
flow if available. Do not bypass authentication in a test intended to
validate registration or login.

If a required test account must be provisioned, use a documented
local-only fixture and clearly distinguish fixture setup from a user
registration journey.

------------------------------------------------------------------------

## 5. Browser test requirements

### A. Application loading and navigation

Verify: - Frontend opens at the configured local URL. - Main application
shell renders. - Static assets load. - No uncaught JavaScript errors. -
No unexpected failed first-party API requests. - Main navigation links
work. - Unknown routes and protected routes behave according to the
current router design. - Browser refresh on nested routes works.

Capture console errors and failed network requests, but redact sensitive
headers and payloads.

### B. Registration journey

If registration is implemented and locally testable:

1.  Open registration page.
2.  Verify form controls and labels.
3.  Submit invalid/missing data.
4.  Verify client/server validation.
5.  Submit valid synthetic registration data.
6.  Verify the expected success or verification state.
7.  Verify the account/tenant was created in the local backend/database.
8.  Verify the correct post-registration navigation.

Do not assume registration automatically logs the user in; follow actual
implementation.

### C. Login and session journey

1.  Open login page.
2.  Submit invalid credentials and verify safe error feedback.
3.  Log in with a synthetic test account.
4.  Verify successful navigation.
5.  Verify the authenticated session is reflected in the UI.
6.  Refresh the browser and verify session persistence according to
    cookie/token design.
7.  Open a protected route in a fresh unauthenticated context and verify
    the expected redirect/denial.
8.  Verify logout invalidates or clears the session.
9.  Verify protected pages are inaccessible after logout.

Do not print or persist raw JWTs, cookies, authorization headers, or
credentials.

### D. Dashboard journey

After authentication:

-   Verify dashboard page renders without fatal errors.
-   Verify KPI cards and statistics load from the real API.
-   Verify loading, empty, and error states where testable.
-   Verify transaction and alert counts are consistent with backend
    data.
-   Verify tenant-specific data is displayed.
-   Verify refresh/reload updates or preserves the expected values.

Use backend/API/database assertions to confirm that displayed values are
not merely static placeholders.

### E. Transaction journey

1.  Log in as a synthetic tenant user.
2.  Open the transaction submission/ingestion UI if present.
3.  Submit a valid normal synthetic transaction.
4.  Verify client-side validation and submission state.
5.  Verify the actual backend request and response.
6.  Wait for asynchronous scoring using bounded polling.
7.  Verify the transaction is persisted in PostgreSQL.
8.  Verify the rules-only decision and score.
9.  Verify the transaction appears in the frontend list/details view.
10. Verify visible values match API/database values.

Also test invalid form data, server validation errors, duplicate
submissions, and safe retry behavior according to the actual UI
contract.

If the product does not expose manual transaction submission in the UI,
do not invent it. Test the real UI transaction listing/details journey
and use a supported local API/ingestion fixture to create synthetic
transactions.

### F. Fraud alert journey

Use real rule-engine processing, not mocked responses.

Test representative cases derived from actual rule implementation:

-   Normal transaction with no triggered rule.
-   R1 duplicate invoice.
-   R3 velocity burst.
-   R5 impossible travel, if its required transaction history can be
    safely prepared.
-   At least one additional implemented rule scenario if practical.

For each applicable case: 1. Create/submit the synthetic transaction
through the actual UI or supported local ingestion API. 2. Wait for
scoring and persistence. 3. Verify the actual backend decision, score,
rule IDs and reasons. 4. Verify alert creation when the configured
behavior requires it. 5. Open the alert UI. 6. Verify the alert appears
with the correct severity, rule/reason, transaction reference, and risk
information. 7. Open alert details if implemented and verify
consistency.

Do not assume every triggered rule must create an alert; inspect the
actual alert threshold and implementation.

### G. Search, filtering and pagination

Where the UI supports them, test: - Transaction search. - Alert
search. - Status/risk/severity filters. - Date filters. - Pagination. -
Empty result states. - Clearing filters. - Invalid query parameters or
failed requests.

Verify the results against actual API responses and tenant scope.

### H. Tenant isolation

Use two separate synthetic tenants and authenticated browser contexts.

Verify: - Tenant A sees only Tenant A's transactions and alerts. -
Tenant B sees only Tenant B's transactions and alerts. - Tenant A cannot
access Tenant B's detail page by manually entering a URL or
identifier. - Tenant A cannot retrieve Tenant B's data by changing
client-side parameters. - Direct API requests made with Tenant A
credentials cannot access Tenant B resources. - UI displays the correct
tenant identity/context if supported.

Do not treat hidden UI elements alone as proof of isolation. Confirm
backend authorization and API responses.

### I. Error handling and resilience

Test relevant cases: - API returns 401/403. - API returns 404. - API
returns 422 validation errors. - API returns 5xx or becomes temporarily
unavailable in a controlled test. - Network request timeout/failure. -
Expired/invalid session. - Empty dashboard/list response.

Verify users receive understandable feedback and the browser does not
expose stack traces, credentials, tokens, or internal secrets.

Do not take down shared services or disrupt other tests to simulate
failures. Prefer controlled request interception only for isolated UI
error-state tests; label these as mocked UI tests rather than live
integration tests.

### J. Logout and protected navigation

Verify: - Logout control works. - Session state is cleared. - Protected
pages redirect or deny access after logout. - Browser back navigation
does not expose authenticated data. - Refresh after logout remains
unauthenticated.

------------------------------------------------------------------------

## 6. Full-stack verification requirements

For critical E2E scenarios, collect evidence across these layers:

1.  Browser action and visible UI result.
2.  Actual HTTP request/response (redacted).
3.  Backend transaction/alert state.
4.  PostgreSQL persisted record.
5.  Redis or event pipeline evidence where relevant and safe.
6.  Final frontend display.

For asynchronous processing: - Poll a real API or database query until
the expected state appears. - Use a finite timeout and a clear failure
message. - Avoid unbounded polling and arbitrary sleeps. - Record
processing latency where practical.

Do not claim Kafka/Redpanda, Redis, or PostgreSQL end-to-end behavior
based only on mocked browser requests.

------------------------------------------------------------------------

## 7. Browser diagnostics and artifacts

Capture: - Browser console errors. - Unhandled page errors. - Failed
first-party network requests. - Failed test screenshots. - Playwright
trace on failure. - Optional video for failed journeys if storage is
reasonable.

Store artifacts in a dedicated test output directory and ensure: -
Authentication data and secrets are not included. - Screenshots do not
expose passwords, tokens, or private customer data. - Traces are
reviewed/redacted before sharing. - Test artifacts are excluded from Git
unless intentionally retained as sanitized examples.

------------------------------------------------------------------------

## 8. Test execution stages

Run tests in stages:

### Stage 1 --- Readiness

-   Validate Compose configuration.
-   Confirm required services healthy.
-   Confirm frontend URL and API health.
-   Confirm migration head.
-   Confirm local browser can reach the frontend.

### Stage 2 --- Browser smoke tests

Run: - App loads. - Main navigation. - Login page. - Unauthenticated
protected-route behavior. - No fatal console errors.

### Stage 3 --- Authentication tests

Run registration/login/session refresh/logout journeys.

### Stage 4 --- Dashboard and data tests

Run dashboard, transaction listing/details, alert listing/details,
filters and pagination.

### Stage 5 --- Critical full-stack fraud journeys

Run normal, R1, R3 and R5 representative transaction scenarios where
supported. Verify browser, API, rules-only scoring, PostgreSQL and
frontend consistency.

### Stage 6 --- Tenant isolation and error handling

Run two-tenant browser/API security tests and controlled UI error-state
tests.

### Stage 7 --- Regression

Run all E2E tests again and rerun the existing backend pytest suite:

``` bash
docker compose exec api pytest -q
```

Run the existing host pytest suite using the repository's documented
command as well if practical.

Do not rerun destructive or duplicate data-creation scenarios without
unique IDs and safe cleanup.

------------------------------------------------------------------------

## 9. Reporting

Create `playwright_e2e_report.md` in the repository root.

Include:

1.  Executive summary: PASS / PASS WITH BLOCKERS / FAIL.
2.  Git branch and commit.
3.  Local frontend/API URLs.
4.  Docker services and health.
5.  Browser and Playwright/Pytest versions.
6.  Dependencies/configuration changed.
7.  Exact commands executed.
8.  Test counts: collected, passed, failed, skipped, duration.
9.  Results by journey:
    -   App loading/navigation
    -   Registration
    -   Login/session/logout
    -   Dashboard
    -   Transactions
    -   Fraud alerts
    -   Search/filter/pagination
    -   Tenant isolation
    -   Error handling
10. Critical full-stack evidence:
    -   Synthetic transaction IDs
    -   Actual decisions and scores
    -   Triggered rules
    -   Alert IDs/severities
    -   API results
    -   Persistence verification
    -   UI display verification
11. Browser console and network findings.
12. Screenshots/traces/videos generated and their paths.
13. Failures, root causes, and reproduction steps.
14. Test data cleanup results.
15. Mocked versus real integration test distinctions.
16. Unverified/blocked areas.
17. Final local full-stack readiness assessment.

Do not include credentials, raw cookies, JWTs, API keys, or full
connection strings.

------------------------------------------------------------------------

## 10. Completion criteria

Report **PASS** only when: - The real local frontend loads and browser
journeys execute. - Authentication/session journeys pass where
implemented. - Dashboard and relevant data views match backend
results. - At least the supported critical transaction/fraud journeys
pass. - PostgreSQL persistence is verified for critical transaction
scenarios. - Alert creation and display are verified where the product
behavior requires them. - Tenant isolation is verified through
backend/API authorization, not just UI hiding. - No critical browser or
backend failure remains. - Test data cleanup is safe and documented. -
Existing backend pytest regression remains green.

Report **PASS WITH BLOCKERS** if the core UI journeys work but a
required external/local dependency or unsupported product flow prevents
full verification.

Report **FAIL** if a critical authentication, tenant-isolation,
transaction, fraud-alert, persistence, or frontend/backend integration
path is broken.

If registration, manual transaction submission, or another assumed UI
flow does not exist, document it as not implemented rather than
fabricating a test.

Do not claim full-stack E2E success from mocked API tests alone.

------------------------------------------------------------------------

## 11. Final response

At completion, summarize: - Overall status. - Number of browser tests
passed/failed. - Critical full-stack journeys verified. - Whether
database persistence was confirmed. - Whether tenant isolation passed. -
Main failures/blockers. - Report location: `playwright_e2e_report.md`.

Do not deploy anything, modify production infrastructure, or change
fraud rules.
