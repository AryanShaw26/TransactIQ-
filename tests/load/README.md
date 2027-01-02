# TransactIQ k6 Load Tests

## Prerequisites

- Docker Compose stack running locally
- k6 installed (`k6 version`)
- Host Python dependencies `httpx`, `psycopg`, `redis`, `python-dotenv`

## Run

Use the runner so that it creates a dedicated tenant/API key, sets local-only
environment variables, preserves JSON output, and cleans up only the run tenant.

```powershell
.\tests\load\run-load-tests.ps1 -Test smoke
.\tests\load\run-load-tests.ps1 -Test api-load
.\tests\load\run-load-tests.ps1 -Test ingestion
.\tests\load\run-load-tests.ps1 -Test pipeline
.\tests\load\run-load-tests.ps1 -Test fraud-rules
.\tests\load\run-load-tests.ps1 -Test all-safe
```

`all-safe` runs smoke, API reads, concurrency, arrival rate, pipeline, and fraud
rules. It does not run stress, spike, or soak tests.
