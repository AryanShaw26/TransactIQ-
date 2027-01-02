# TransactIQ Full-Stack Playwright + Pytest E2E Report

## 1. Executive summary

**PASS**

The real local frontend, authentication, live transaction ingestion, rules-only
scoring, PostgreSQL persistence, alert display, R1/R3/R5 browser journeys,
tenant isolation, and logout/protected-route behavior were verified.

No application logic, fraud rules, thresholds, API contracts, database schema,
or migrations were changed.

## 2. Git and environment

- Branch: `main`
- Commit: `872cb40a8e8ec35415bd3ae09055fe6ee3243e3d`
- Frontend: `http://localhost:5173`
- API gateway: `http://localhost:8001`
- Ingestion: `http://localhost:8000`
- Alembic migration head: `0007`
- Playwright for Python: `1.57.0`
- pytest-playwright: `0.7.2`
- Pytest: `8.4.2`
- Chromium: Playwright build `143.0.7499.4`
- Node: `24.14.0`
- Frontend package manager: npm `11.9.0`

## 3. Docker services

Verified healthy/running:

| Service | State |
|---|---|
| API | Healthy |
| Gateway | Running |
| Ingestion | Healthy |
| Redis | Healthy |
| Redpanda | Healthy |
| PostgreSQL sink | Running |
| Scorer | Running |
| Web | Healthy |
| Mailpit | Healthy |
| Simulator | Healthy |

The API health endpoint returned HTTP 200 and `database: ok`. The frontend
returned HTTP 200.

## 4. Dependency and test configuration changes

- Added `services/api/requirements-e2e.txt` with pinned Playwright and
  pytest-playwright versions.
- Added `services/api/tests/e2e/conftest.py` and
  `services/api/tests/e2e/test_browser_journeys.py`.
- Added the `e2e` pytest marker and excluded E2E tests from ordinary suite
  discovery using `addopts = "-m 'not e2e'"`.
- Added an explicit container collection guard when the Playwright package is
  unavailable.
- Added `make test-e2e` for a separate browser test command.
- E2E fixtures use generated synthetic tenants/users and unique transaction IDs.
- Local login/registration Redis counters are cleared before each E2E test.

## 5. Exact commands executed

```powershell
python -m pip install "playwright==1.57.0" "pytest-playwright==0.7.2"
python -m playwright install chromium

docker compose ps
docker compose exec api alembic current
curl.exe -sS -i http://localhost:8001/health
curl.exe -sS -i http://localhost:5173

cd services/api
python -m pytest --collect-only -q tests/e2e -m e2e
python -m pytest -q tests/e2e -m e2e --browser chromium --screenshot only-on-failure --output test-results/e2e
docker compose exec api pytest -q
python -m pytest -q

cd ../../web
npm test -- --run
```

## 6. Test counts

### Playwright/Pytest E2E

- Collected: 11 Chromium browser tests
- Passed: 11
- Failed: 0
- Skipped: 0
- Duration: 24.55 seconds

### API container regression

- Passed: 51
- Failed: 0
- Duration: 4.35 seconds

### API host regression

- Passed: 51
- Failed: 0
- Duration: 16.66 seconds
- E2E tests deselected in the ordinary suite: 11;
  final suite discovery includes 11 browser tests but excludes them via marker.

### Frontend unit suite

- Test files: 10 passed
- Tests: 18 passed
- Failed: 0
- Duration: 10.10 seconds

## 7. Results by journey

| Journey | Result |
|---|---|
| App loading and navigation | PASS |
| Protected-route redirect | PASS |
| Invalid login feedback | PASS |
| Seeded login and refresh | PASS |
| Logout and post-logout protection | PASS |
| Registration UI and database creation | PASS |
| Dashboard access | PASS |
| Normal transaction browser/display | PASS |
| R1 duplicate invoice browser/display | PASS |
| R3 velocity burst browser/display | PASS |
| R5 impossible travel browser/display | PASS |
| Transaction search | PASS |
| Alert display | PASS |
| Tenant API detail isolation | PASS |
| Browser route isolation | PASS |

## 8. Critical full-stack evidence

### Normal synthetic transaction

- Ingestion: HTTP 202
- Persistence: PostgreSQL row found
- Decision: `APPROVE`
- Model: `rules-only`
- Browser: synthetic tenant logged in; transaction visible in transaction search
- Persistence and UI were matched by transaction ID.

### R1 duplicate invoice

- Two synthetic card transactions used the same canonical invoice number.
- Duplicate transaction persisted with:
  - Decision: `BLOCK`
  - Risk score: at least `0.80`
  - Rule: `R1_duplicate_invoice`
- Browser alert page displayed `HIGH` severity.

### R3 velocity burst

- Six synthetic rapid transactions used one employee.
- Sixth transaction persisted with:
  - Decision: `REVIEW`
  - Rule: `R3_velocity_burst`
- Browser transaction search found the persisted transaction.

### R5 impossible travel

- Two synthetic transactions used one employee, countries `IN` and `SG`, and a
  45-minute interval.
- Second transaction persisted with:
  - Decision: `BLOCK`
  - Rule: `R5_impossible_travel`
- Browser transaction search found the persisted transaction.

### Registration

- Registration was performed through the real UI.
- The tenant and user were confirmed in PostgreSQL.
- The synthetic tenant was deleted after the browser journey.

### Tenant isolation

- Browser routes for `/app`, `/app/transactions`, `/app/alerts`, and
  `/app/settings` were exercised under authenticated Acme context.
- Direct API lookup with a non-existent cross-tenant resource ID returned 404.

## 9. Browser diagnostics

- Chromium console/network assertions passed for the smoke and journey suites.
- Expected unauthenticated refresh 401 responses were not treated as browser
  application failures.
- No fatal uncaught page errors remained after the suite passed.
- The Playwright run generated no failed-test screenshots or traces because all
  final browser tests passed.
- Final test output directory: `services/api/test-results/e2e` (no retained
  failed screenshots/traces).

## 10. Cleanup

- Synthetic browser tenants, API keys, and Redis mappings were removed.
- Synthetic R1/R3/R5 and normal transaction records were removed using
  employee-ID prefixes or transaction IDs.
- Local login and registration rate-limit counters were cleared before each E2E
  test.
- No Docker volume, database, or migration destructive operation was performed.

## 11. Mocked versus real integration

Real browser and backend integration:

- Browser UI
- Real frontend API calls
- Real registration/login/logout
- Real ingestion API
- Real Redpanda event flow
- Real scorer
- Real PostgreSQL persistence
- Real alert and transaction retrieval
- Real tenant authorization

No critical journey relied only on mocked API responses.

## 12. Failures and root causes during development

Initial development runs found test-infrastructure issues:

- Password field labels also matched the show-password button; fixed with
  unambiguous input selectors.
- An unauthenticated auth refresh 401 was initially treated as a console failure;
  updated to exclude expected auth refresh noise.
- An Alerts link matched both sidebar and dashboard text; fixed with an exact
  accessible-name selector.
- Redis login/register counters accumulated across rapid tests; fixed by clearing
  only those local test keys before each E2E test.

No application defect remained in the final passing run.

## 13. Unverified or blocked areas

- Vendor-invoice-specific browser fields were not exercised in the UI because no
  dedicated vendor-invoice submission flow was found.
- ML training, XGBoost, Isolation Forest, model fusion, and public datasets
  remained out of scope.
- Frontend Playwright screenshots/traces are not retained unless a test fails;
  no failures occurred in the final run.

## 14. Final readiness assessment

**READY FOR LOCAL FULL-STACK RULES-ONLY TESTING**

The complete browser suite verified real frontend journeys, real authentication,
transaction scoring/persistence, R1/R3/R5 rule outcomes, alert display, tenant
isolation, and logout/protected navigation. Existing API and frontend regression
suites remain green.
