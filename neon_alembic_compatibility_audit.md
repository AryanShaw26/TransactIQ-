# TransactIQ Neon / Alembic Compatibility Audit

**Audit scope:** Repository-only, read-only review of the database configuration, all
Alembic revisions `0001`–`0007`, runtime database access, and Render deployment setup.
**No Neon connection, Alembic command, migration, database query, grant, or schema change
was performed.** The local `.env` file was not inspected; no credentials are included here.

## Overall assessment

**Final recommendation: NOT READY FOR NEON MIGRATION**

The migration scripts are a complete, linear chain and their PostgreSQL features are
compatible with PostgreSQL 18. The configuration supports synchronous Alembic migrations
using psycopg 3 and SQLAlchemy 2.x. However, production readiness is blocked by:

1. **FAIL — Render API image build context mismatch.** `render.yaml` builds the API with
   the repository root as its Docker context, while `services/api/Dockerfile` copies
   `requirements.txt`, `requirements-dev.txt`, and the API application as though the
   context were `services/api`. Those files are not at the root, so the declared Render
   build is not compatible with the Dockerfile as written.
2. **FAIL — Runtime table/sequence access is not arranged.** The stated
   `transactiq_app` grants only schema `USAGE`, which is not sufficient for API and worker
   reads/writes. No table or sequence grants/default privileges are configured in the
   repository. Without grants applied for the objects created by the migrator, runtime
   access will fail.
3. **FAIL — Render has one `DATABASE_URL` setting for migration and runtime.** The
   existing migration command reads `DATABASE_URL`, and the API and worker services also
   use that variable. That does not implement the required separation between the
   migrator and application roles. Render needs a separate direct-endpoint
   `MIGRATOR_DATABASE_URL`, used only by the pre-deploy command.
4. **WARNING — No explicit migration mutual-exclusion mechanism exists.** Alembic’s
   version table is not a cross-process migration lock. Prevent overlapping or
   independently launched migration runs.

The assessment is based on source/configuration review only. Actual Neon role grants,
connection settings, Render dashboard values, and a fresh-database migration result are
**NOT VERIFIED**.

## Phase 1 — Alembic configuration

| Finding | Status | Evidence / assessment |
|---|---|---|
| Database URL loading | **PASS** | `services/api/app/config.py` defines `Settings.database_url`. Pydantic Settings reads process environment variables and also names `.env` as a local env file. Process environment values take precedence. `migrations/env.py` calls `get_settings().database_url`; it does not read a URL from `alembic.ini`. |
| Driver URL | **PASS** | The example/default URL uses `postgresql+psycopg://`. API requirements pin SQLAlchemy 2.1.10, Alembic 1.20.1, and psycopg 3.3.10 (also `psycopg-binary`). The URL scheme is valid for psycopg 3. |
| Alembic URL handling | **PASS** | `alembic.ini` contains no `sqlalchemy.url`. Online `env.py` explicitly assigns `get_sync_url()` to `sqlalchemy.url`; offline mode supplies the same URL directly. |
| Migration execution mode | **PASS** | The API uses `create_async_engine` for application sessions. Alembic instead uses synchronous `engine_from_config`, `pool.NullPool`, a synchronous connection context, and `context.begin_transaction()`. psycopg 3 supports both sync and async usage; this is a valid split. |
| SQLAlchemy 2.x API use | **PASS** | The migration environment uses current SQLAlchemy engine APIs and Alembic context APIs, and the requirements pin SQLAlchemy 2.x. Static source review found no SQLAlchemy 1.x-only engine construction pattern. |
| Render environment loading | **PASS** | `render.yaml` declares `DATABASE_URL` as a Render-managed (`sync: false`) variable. Environment variables supplied by Render are available to Pydantic Settings. Render must also provide the existing production settings required by `Settings` validation, including a valid `JWT_SECRET`. The `.env` file is a local fallback, not a production configuration mechanism. |
| Configured migration connection timeouts | **WARNING** | `env.py` does not set a connect timeout or statement timeout. Use supported URL options such as `connect_timeout` if desired, and configure operational timeouts deliberately. No migration timeout value is verified here. |
| Connection lifecycle | **WARNING** | The online migration connection is scoped with `with connectable.connect()` and `NullPool`, so the connection is closed at the end of the run and no persistent SQLAlchemy pool is retained. The local engine is not explicitly disposed; this one-shot CLI lifecycle is normally short-lived, but explicit cleanup is not present. |

### Environment URL format

Use the SQLAlchemy psycopg URL form:

```text
postgresql+psycopg://<role>:<password>@<host>:5432/<database>?sslmode=require
```

Keep actual values in Render secret environment variables only. For the migration
connection, `<host>` must be the **direct Neon endpoint**, not the `-pooler` endpoint.
For runtime, a pooled Neon endpoint is appropriate when the application’s connection
budget and transaction-pooling compatibility have been considered.

## Phase 2 — Migration chain and schema audit

### Chain integrity

| Order | File / revision | `down_revision` | Tables and notable operations | Status |
|---:|---|---|---|---|
| 1 | `0001_companies_and_settings.py` / `0001` | `None` | `companies`, `departments`, `company_licenses`, `company_settings`; checks, primary/unique keys, company foreign keys, UUID server defaults, timestamps, and two company indexes. | **PASS** |
| 2 | `0002_users_and_auth_tokens.py` / `0002` | `0001` | `users`, `refresh_tokens`, `email_tokens`; tenant and role checks, unique token/email constraints, cascading/user references, and supporting indexes including a partial email-token index. | **PASS** |
| 3 | `0003_transactions.py` / `0003` | `0002` | `transactions`; numeric and decision checks, JSONB `reasons`, company FK, unique company/transaction key, descending and partial indexes. | **PASS** |
| 4 | `0004_alerts.py` / `0004` | `0003` | `alerts`; `BIGINT GENERATED ALWAYS AS IDENTITY`, status/severity checks, composite transaction FK, reviewer FK, unique transaction constraint, and index. | **PASS** |
| 5 | `0005_api_keys.py` / `0005` | `0004` | `api_keys`; UUID server default, company FK, unique key hash, and index. | **PASS** |
| 6 | `0006_vendor_invoices.py` / `0006` | `0005` | `vendors`, `vendor_invoices`, `vendor_invoice_items`; composite FKs, unique/check constraints, timestamps, and indexes. | **PASS** |
| 7 | `0007_vendor_history_replay.py` / `0007` | `0006` | `vendor_history_processed`; JSONB snapshot, company FK, composite primary key, domain check, lookup index, and partial unique index on invoice source transaction. | **PASS** |

The files contain one revision each, identifiers are unique, and the chain is linear from
`0001` through `0007` with no missing dependency or branch. `0007` is the head. This
agrees with the project context that the existing local migration revision is `0007`;
the local database was not queried for this audit.

### Schema features

| Feature | Status | Assessment |
|---|---|---|
| Tables / primary keys | **PASS** | The seven revisions create 14 application tables, including `vendor_history_processed`, in dependency order. |
| Foreign keys | **PASS** | Explicit FKs include tenant/company cascades, user/token relations, transaction/alert relations, and vendor/invoice/item relations. Some identifier-like columns (for example `company_licenses.revoked_by_user_id` and `vendor_invoices.source_txn_id`) have no FK in the migration or corresponding ORM model. |
| Unique constraints / indexes | **PASS** | Unique constraints, regular indexes, descending indexes, partial indexes, and the `0007` partial unique index are represented in migration code. |
| Enums | **PASS** | No PostgreSQL enum types are created. Domain/status/role values are stored as text and constrained with `CHECK` expressions. |
| JSON | **PASS** | JSONB is used for transaction reasons and replay snapshots; defaults use PostgreSQL JSONB casts. |
| PostgreSQL-specific SQL | **PASS** | PostgreSQL types, partial indexes, descending index expressions, regex checks, identity syntax, JSONB casts, and `gen_random_uuid()` are present. No unsupported extension installation or custom SQL function is declared. |
| Defaults | **PASS** | Server-side defaults include `now()`, UUID generation, booleans/numbers/text, JSONB values, and `alerts.status`. Defaults are expressed in migration DDL. |
| Extensions | **PASS** | No `CREATE EXTENSION` operation is present. PostgreSQL 18 provides `gen_random_uuid()` without a project migration installing `pgcrypto`. |
| Sequences / identity | **PASS** | No `SERIAL` or explicit sequence is declared. The only generated sequence is owned by the `alerts.alert_id` identity column. The runtime role needs the relevant sequence privilege for generated inserts. |
| Fresh database schema build | **PASS** | Static review finds the chain ordered to satisfy its FK dependencies and no evident extension prerequisite; it is structurally capable of creating the schema on PostgreSQL 18. A real fresh-database build was intentionally not attempted. |

### Model metadata caveat

The ORM `Base.metadata` includes the application models but does not map
`vendor_history_processed`, although revision `0007` creates it and the sink writes it
with SQL. This does not prevent the existing revision chain from applying, but Alembic
autogenerate will not see that table in `target_metadata`. Keep its migration and
downstream schema changes explicit, or add equivalent metadata before relying on
autogenerate as a complete schema comparison.

## Phase 3 — Role and permission compatibility

### Migration connection: `transactiq_migrator`

**Status: PASS, assuming the stated grants apply to the target database and public schema.**

The migrator must have database `CONNECT` and `public` schema `USAGE` and `CREATE`, as
given in the project context. It executes the migration DDL, creates the Alembic version
table, and owns the objects it creates. No migration uses an operation that needs
superuser privileges, an extension install, role administration, or a separately
privileged external service.

Run migrations as `transactiq_migrator`; do not run them as `transactiq_app`. The
migrator’s schema `CREATE` should not be granted to the runtime app role.

### Runtime connection: `transactiq_app`

**Status: FAIL until object privileges are granted.**

The stated schema `USAGE` permission permits name resolution but does not grant data
access to tables or sequences. The API reads and writes company, user, token, transaction,
alert, license, setting, API key, and vendor records. The ingest service reads
`api_keys`; the scorer reads `company_settings` and vendor history; the PostgreSQL sink
inserts/upserts transactions, alerts, vendors, invoices, invoice items, and replay
markers. The application role therefore needs:

- `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on runtime tables in `public` (or narrower
  table grants after a documented least-privilege breakdown). `SELECT` is also needed for
  read predicates and upsert conflict expressions.
- `USAGE` on the identity sequence used by `alerts.alert_id`, to allow generated alert
  inserts. No code path was found that calls `currval()` or `setval()` directly, so
  sequence `SELECT` or `UPDATE` is **not indicated by current code**. If operational
  tooling later calls those functions, grant the corresponding sequence privilege then.
- Schema `USAGE`, already stated in the project context.
- No schema `CREATE`, `REFERENCES`, or `TRIGGER` privilege is indicated for current
  application code.

The repository contains no `GRANT` or `ALTER DEFAULT PRIVILEGES` setup. Actual Neon
default privileges are **NOT VERIFIED**. Before migration, ensure future tables and
sequences created by `transactiq_migrator` are accessible to `transactiq_app`, or apply
equivalent explicit grants after each migration. Default privileges are scoped to the
object-creating role and schema; grants for a different owner will not cover these
migrator-owned objects. Include already-created objects in the grant plan, and avoid
making the app role an object owner.

## Phase 4 — Neon / PostgreSQL 18 compatibility

| Finding | Status | Assessment |
|---|---|---|
| PostgreSQL 18 feature support | **PASS** | The scripts use features available in PostgreSQL 18: identity columns, UUIDs, JSONB, partial indexes, check constraints, and built-in `gen_random_uuid()`. |
| TLS | **NOT VERIFIED** | No Neon SSL setting is hardcoded in application or Alembic code. Neon requires TLS; use the Neon-provided URL options, including `sslmode=require` (and any provider-generated channel-binding option supported by the installed psycopg version). Whether Render secrets currently contain these options is not verified. |
| Runtime pooling | **PASS** | API uses an async SQLAlchemy pool with `pool_pre_ping=True`, `pool_recycle=1800`, default pool size 5 and max overflow 5. Neon’s pooled endpoint is suitable for normal application traffic, but account for the per-process/per-replica connection budget and verify driver/pooler behavior under the chosen deployment size. Raw psycopg connections are used by worker code. |
| Migration pooling | **WARNING** | Alembic uses `NullPool` and a single synchronous connection. Neon documents direct connections for schema migrations; use the direct endpoint, not the `-pooler` endpoint. This avoids transaction-pooler limitations and matches the migration workload. |
| Transactional DDL | **PASS** | `env.py` wraps migrations in `context.begin_transaction()`. PostgreSQL DDL used by these revisions is transactional; no `CREATE INDEX CONCURRENTLY` or other identified non-transactional operation is present. |
| Migration locking | **WARNING** | The code has no explicit advisory lock or other single-run mutex. `alembic_version` tracks applied revisions but should not be treated as a guarantee against concurrent Alembic processes. Use one controlled pre-deploy migration process and do not manually run another migration concurrently. |
| Connection lifecycle / timeouts | **WARNING** | Alembic closes its connection context and does not pool, but migration connect/statement timeout values are not configured in `env.py`. Set provider-appropriate timeouts in the secret URL or deployment command if needed. |
| Neon connectivity / deployed state | **NOT VERIFIED** | No Neon endpoint, SSL negotiation, credentials, actual database settings, grants, or migration execution were accessed. |

## Phase 5 — Render deployment compatibility

### Existing configuration

- `render.yaml` defines a web API service and a `preDeployCommand` of
  `cd /app && alembic upgrade head`.
- The API Dockerfile command starts `uvicorn`; it does **not** run migrations at API
  startup. The worker Dockerfiles/configuration do not declare Alembic startup commands.
  This is the correct shape for avoiding each API replica independently running
  migrations.
- Render declares `DATABASE_URL` as a non-synchronized environment variable for the API,
  ingest, scorer, and PostgreSQL sink. It does not declare a separate migrator URL.
- `autoDeploy` is `false`; this requires a manual/otherwise controlled deploy trigger.
  It does not change the migration semantics but should be considered in the release runbook.

### Render blocker: API Docker context

**FAIL.** `render.yaml` sets `dockerContext: .` for the API, meaning Docker `COPY` sources
are resolved from the repository root. The API Dockerfile is
`services/api/Dockerfile`, but its first copy expects root-level
`requirements.txt` and `requirements-dev.txt`; the repository has these under
`services/api/`, not the root. Its later `COPY . .` also places the repository layout
under `/app` rather than making `services/api/app` the top-level `/app/app` expected by
`uvicorn app.main:app` and Alembic imports. Correct the Docker context/copy paths before
relying on Render pre-deploy or application startup. No Docker build was run.

### Recommended migration execution strategy

Keep migrations out of API and worker startup. After correcting the API image build
context, configure two Render secret variables on the API service:

- `DATABASE_URL`: `transactiq_app` runtime URL; pooled Neon endpoint is suitable for
  normal application traffic.
- `MIGRATOR_DATABASE_URL`: `transactiq_migrator` URL using the direct Neon endpoint and
  TLS-required URL options.

Change the Render pre-deploy command (configuration recommendation only; no file was
changed) to this shell command:

```sh
cd /app && DATABASE_URL="$MIGRATOR_DATABASE_URL" alembic upgrade head
```

This works with the existing `env.py`, which reads `DATABASE_URL`, without changing
application code: the shell assignment overrides `DATABASE_URL` only for the migration
process, while the API runtime keeps its `transactiq_app` value. Verify `/app` is the
actual application working directory after correcting the Docker context. Configure
default table/sequence privileges for the runtime role before the migration creates the
objects. Use only one migration execution per deployment; do not invoke it from replica
startup or start a simultaneous manual run.

**Exact recommended production migration command:**

```sh
cd /app && DATABASE_URL="$MIGRATOR_DATABASE_URL" alembic upgrade head
```

Do not run this until the Docker build-context blocker and grants are resolved and the
Render variables point to the intended Neon database and roles. The command above is a
recommendation, not a command executed during this audit.

## Risks and blockers summary

| Finding | Status | Required before production migration |
|---|---|---|
| API Docker context does not match Dockerfile `COPY` paths/import layout | **FAIL** | Correct the context or Dockerfile paths and validate a build without connecting to Neon. |
| App role has only schema `USAGE`; no runtime table/sequence grants are configured in source | **FAIL** | Arrange `SELECT`/`INSERT`/`UPDATE`/`DELETE` on runtime tables and sequence `USAGE` for the migrator-created identity sequence. Verify default privileges and ownership. |
| One Render `DATABASE_URL` currently serves migration and runtime config | **FAIL** | Add a secret direct-endpoint `MIGRATOR_DATABASE_URL` and use the exact pre-deploy override command above. |
| SSL/TLS parameters and actual secret values | **NOT VERIFIED** | Confirm Render URLs use Neon-required TLS settings without disclosing secrets. |
| Neon direct vs pooled endpoint | **WARNING** | Use direct endpoint for migration; pooled endpoint may be used for runtime after connection-budget checks. |
| Concurrent migration execution | **WARNING** | Restrict migration execution to a single controlled pre-deploy command per release. |
| Actual Neon PostgreSQL 18 run and resulting schema | **NOT VERIFIED** | Run only after the blockers are closed, then independently verify revision `0007`, objects, and runtime access. |

## Repository and provider references

- [`services/api/alembic.ini`](services/api/alembic.ini)
- [`services/api/migrations/env.py`](services/api/migrations/env.py)
- [`services/api/migrations/versions/`](services/api/migrations/versions/)
- [`services/api/app/config.py`](services/api/app/config.py)
- [`services/api/app/db.py`](services/api/app/db.py)
- [`services/api/requirements.txt`](services/api/requirements.txt)
- [`services/api/Dockerfile`](services/api/Dockerfile)
- [`render.yaml`](render.yaml)
- [Neon connection strings and TLS](https://neon.com/docs/connect/connect-from-any-app)
- [Neon connection pooling and direct connections for migrations](https://neon.com/docs/connect/connection-pooling)
- [Render deploy configuration](https://render.com/docs/deploys#pre-deploy-command)
