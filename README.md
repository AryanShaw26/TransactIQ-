# TransactIQ — Version 1 (Product Foundation)

TransactIQ is a multi-tenant corporate spend fraud and anomaly detection platform.
Version 1 delivers the user-facing foundation, authentication, multi-tenancy, Platform Owner company/licence oversight, PostgreSQL schema, frozen OpenAPI contracts, and an application shell populated with deterministic **demo data**.

> **Demo data notice:** Version 1 runs in `DATA_MODE=mock`. All transactions, alerts, analytics, and system health figures are deterministic, illustrative demo data — not measured performance or live processing.

## Prerequisites

- Docker Desktop with Compose v2
- Git
- Node.js 20.19 LTS or newer
- Python 3.12+
- GNU Make (optional; commands are listed in `Makefile`)

## Quick start

1. Copy `.env.example` to `.env` and replace `JWT_SECRET` with a random value of at least 32 characters:

   ```powershell
   Copy-Item .env.example .env
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Paste the generated value into `.env`. Never commit `.env` or use the example credentials outside development.

2. Start all services (`postgres`, `mailpit`, `api`, `web`):

   ```bash
   make up
   ```

3. Open the applications:
   - Web app: http://localhost:5173
   - API docs: http://localhost:8001/docs
   - Mailpit (dev email inbox): http://localhost:8025

4. Seed development accounts (Platform Owner + `acme-demo` and `globex-demo` tenants):

   ```bash
   make seed-dev
   ```

5. Run tests:

   ```bash
   make test
   ```

For an API-only host run, use `DATABASE_URL` with `localhost` rather than the Compose hostname `postgres`.
The checked-in `.env.example` is configured for services running inside Compose.

## Development commands

| Command | Purpose |
|---|---|
| `make up` / `make down` | Build and start / stop the Compose services |
| `make logs` | Follow service logs |
| `make test-api` / `make test-web` | Run backend / frontend unit and contract tests |
| `make lint` | Run API Ruff and web ESLint |
| `make migrate` | Apply database migrations |
| `make gen-api` | Export OpenAPI and regenerate the TypeScript schema |
| `make brand` | Regenerate public brand assets |
| `make seed-dev` | Create the documented local demo accounts and sample tenants |
| `make e2e` | Run the optional Playwright walkthrough when Playwright is installed |

The frontend can also be run locally with `cd web; npm ci; npm run dev`. The API test suite
can be run with `cd services/api; python -m pytest -q`; it does not require the database for
its unit and mock-provider tests. Docker Compose integration, migrations, and manual email
flows require Docker Desktop to be running.

## Repository layout

- `brand-source/` — Original `TransactIQ_Shield_Logo.png`
- `docs/` — architecture, decisions, exact dependency versions and results
- `infra/` — Postgres init SQL and production nginx config
- `scripts/` — Brand asset generator and dev seed script
- `services/api/` — FastAPI backend, Alembic migrations, OpenAPI exporter, pytest suite
- `services/{ingest,scorer,sinks,simulator,ml,loadtest}/` — Reserved for Version 2/3
- `web/` — React + TypeScript + Vite SPA

## What Version 1 does not do

Version 1 does not ingest live transactions, run Redpanda/Kafka or Redis, execute ML/rule scoring, or run the Attack Simulator. Those capabilities arrive in Versions 2 and 3.

## Host PostgreSQL 18 setup (recommended local dev)

By default, `docker-compose.yml` no longer starts a `postgres` container (it is kept behind the `localdb` profile for clean clones/CI).

1. Prepare the `transactiq` role, `transactiq` and `transactiq_test` databases, `pg_hba.conf`, and firewall on your host PostgreSQL 18 server (see the Database Migration Guide).
2. Set your local `.env`:

   ```dotenv
   DATABASE_URL=postgresql+psycopg://transactiq:<PASSWORD>@host.docker.internal:5432/transactiq
   TEST_DATABASE_URL=postgresql+psycopg://transactiq:<PASSWORD>@host.docker.internal:5432/transactiq_test
   REDIS_PASSWORD=<LONG_RANDOM_VALUE>
   REDIS_URL=redis://:<LONG_RANDOM_VALUE>@redis:6379/0
   DB_POOL_SIZE=5
   DB_MAX_OVERFLOW=5
   ```

3. Run migrations **once** as a separate step (never inside API replica startup):

   ```bash
   docker compose build api
   docker compose run --rm api sh -c "python scripts/wait_for_db.py && alembic upgrade head"
   ```

4. Start services (with nginx `gateway` publishing `:8001` so `--scale api=3` works):

   ```bash
   docker compose up -d redis api gateway web
   docker compose up -d --scale api=3
   ```

To use the containerised database instead: `docker compose --profile localdb up -d postgres`.

## Troubleshooting

- **Compose cannot find `.env`:** copy `.env.example` to `.env`, then set `JWT_SECRET` before `make up`.
- **Docker services do not start:** make sure Docker Desktop is running and `docker compose version` succeeds.
- **Test database missing:** The Postgres init script runs only on a fresh volume. Run `make db-reset`.
- **Types out of sync:** Run `make gen-api` to regenerate `web/src/api/schema.d.ts` from `/openapi.json`.
- **Mail not visible:** open Mailpit at http://localhost:8025 and confirm the API is configured to use `mailpit:1025` from inside Compose.

## Version 1 boundaries

All transaction, alert, analytics and system-health values are deterministic demo data. Review
actions update only an in-memory demo overlay and reset when the API restarts. The app does not
process live transactions and its illustrative throughput, latency, lag and replica figures are
not performance measurements. See the [architecture](docs/architecture.md) and
[decisions](docs/decisions.md) for implementation and contract details.
