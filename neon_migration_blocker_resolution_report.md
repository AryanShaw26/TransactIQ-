# Neon Migration Blocker Resolution Report

## Status

**READY WITH CONDITIONS**

All three repository-level FAIL findings from
[`neon_alembic_compatibility_audit.md`](neon_alembic_compatibility_audit.md) have been
addressed:

1. Render now builds the API with the API directory as Docker context.
2. A repeatable SQL script grants runtime table and sequence access and sets
   migrator-specific default privileges.
3. Render now declares separate runtime and migration URLs and uses the migrator URL
   only in its pre-deploy migration command.

The local API image build, Compose configuration, API ASGI startup, Alembic configuration,
environment loading, and static permission-script checks passed. This is **not** a Neon
migration result: no Neon connection was made, no production SQL was executed, and no
migration was run. Before production migration, the operator must populate and verify the
Render secret values and execute the permission script as described below.

## Changed files

| File | Change |
|---|---|
| [`render.yaml`](render.yaml) | API Docker context now points to `./services/api`; declares `MIGRATOR_DATABASE_URL`; documents the expected role/endpoint/TLS for each secret; pre-deploy command overrides `DATABASE_URL` with the migrator URL. |
| [`neon_runtime_permissions.sql`](neon_runtime_permissions.sql) | New repeatable permission script for the existing runtime tables/sequences and future objects created by `transactiq_migrator`. |
| [`neon_migration_blocker_resolution_report.md`](neon_migration_blocker_resolution_report.md) | This report. |

`services/api/Dockerfile` did not need a change: its `COPY requirements.txt
requirements-dev.txt ./` and `COPY . .` paths are correct when the build context is
`services/api`. `docker-compose.yml` was not changed; it already builds the API from
`./services/api`.

No migration files, application logic, local database configuration, data, R1–R8 rules,
or ML files were changed.

## Resolution details

### 1. Render Docker context

`render.yaml` now uses:

```yaml
dockerfilePath: ./services/api/Dockerfile
dockerContext: ./services/api
```

The Dockerfile’s working directory remains `/app`. With the API directory as context,
`requirements.txt`, `requirements-dev.txt`, `app/`, `alembic.ini`, and `migrations/` are
copied to the locations expected by `uvicorn app.main:app` and Alembic. Existing local
Compose configuration uses the same context and remains unchanged.

### 2. PostgreSQL runtime permissions

[`neon_runtime_permissions.sql`](neon_runtime_permissions.sql) is designed to be run as
`transactiq_migrator` in the dedicated TransactIQ database:

- It verifies `current_user` before making grants.
- It grants `SELECT`, `INSERT`, `UPDATE`, and `DELETE` on existing public-schema tables
  to `transactiq_app`.
- It grants `USAGE` on existing public-schema sequences. This covers generated inserts
  for `alerts.alert_id`.
- It sets default table and sequence privileges **specifically for objects created by
  `transactiq_migrator`** in `public`.
- It does not create roles, change role attributes, grant superuser, grant `CREATE` on
  `public`, or change schema ownership.
- It is transaction-wrapped and safe to re-run; running it after migrations applies
  existing-object grants, including to the identity sequence.

The project context already states that `transactiq_app` has schema `USAGE` and database
`CONNECT`; the script deliberately does not attempt to modify those grants. It also
does not grant sequence `SELECT` or `UPDATE`, because application code does not call
`currval()` or `setval()`.

**Operator sequence:** run this script as `transactiq_migrator` before the first
migration, so default privileges are in place for newly created objects. Run it again
after migrations to cover existing objects and the identity sequence. Repeat after any
future migration batch if needed; default privileges continue to cover new objects
created directly by `transactiq_migrator`.

The script was reviewed statically only. It was not executed against Neon or any local
database.

### 3. Database URL separation

`render.yaml` declares two `sync: false` secrets on the API service:

- `DATABASE_URL`: configure in the Render dashboard with the `transactiq_app` role, a
  Neon pooled endpoint, and TLS enabled (`sslmode=require`).
- `MIGRATOR_DATABASE_URL`: configure with the `transactiq_migrator` role, Neon’s direct
  endpoint (not `-pooler`), and TLS enabled (`sslmode=require`).

The new pre-deploy command is:

```sh
cd /app && DATABASE_URL="$MIGRATOR_DATABASE_URL" alembic upgrade head
```

The shell assignment applies to the migration process only. The API process retains the
runtime `DATABASE_URL`; API startup remains `uvicorn` only. No Alembic command was added
to API or worker startup.

The repository manifest declares the secrets but cannot establish or verify the actual
Render dashboard values. Keep those values secret and verify the database, role,
endpoint type, and TLS query options in Render before deployment.

## Validation performed

All tests below were local/container validation only. The dummy `.invalid` connection
URLs used for settings checks were never opened as database connections.

| Test | Exact command / method | Result |
|---|---|---|
| API Docker image build | `docker compose build api` | **PASS.** `transactiq-api` built successfully from the existing Compose API context (`./services/api`), which now matches Render’s configured context. Docker used cached image layers. |
| Docker Compose validation | `docker compose config -q` | **PASS.** Exit code 0; Compose configuration remains valid. |
| Render YAML validation | Python/PyYAML parsed `render.yaml`; assertions checked API context, Dockerfile path, exact pre-deploy command, and presence of both URL variables. | **PASS.** |
| API import and ASGI startup | `docker run --rm -e ENVIRONMENT=development -e JWT_SECRET=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --entrypoint python transactiq-api:latest -c "from fastapi.testclient import TestClient; from app.main import app; client=TestClient(app); response=client.get('/openapi.json'); assert response.status_code == 200; print('API import and ASGI startup: PASS')"` | **PASS.** Import and ASGI lifespan/startup succeeded; OpenAPI returned HTTP 200. The test did not call `/health` or issue a database connection. A pre-existing Starlette/httpx deprecation warning was emitted by TestClient. |
| Alembic configuration inspection | `docker run --rm -e ENVIRONMENT=development -e JWT_SECRET=aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa --entrypoint python transactiq-api:latest -c "from alembic.config import Config; from alembic.script import ScriptDirectory; config=Config('alembic.ini'); assert config.get_main_option('script_location') == 'migrations'; scripts=ScriptDirectory.from_config(config); assert scripts.get_current_head() == '0007'; assert scripts.get_revision('0007').down_revision == '0006'; print('Alembic config and revision head: PASS', scripts.get_current_head())"` | **PASS.** Configuration resolves `migrations`; the locally loaded graph reports head `0007` with parent `0006`. No migration or database access occurred. |
| Environment-variable loading | Container started with dummy `DATABASE_URL=postgresql+psycopg://transactiq_migrator:test-only@ep-audit-direct.invalid/transactiq?sslmode=require`; `docker run ... --entrypoint python transactiq-api:latest -c "from app.config import get_settings; assert 'transactiq_migrator' in get_settings().database_url and '-direct' in get_settings().database_url and 'sslmode=require' in get_settings().database_url"` | **PASS.** Pydantic Settings selected the process environment value. No connection was attempted. |
| Permission SQL static review | Inline Python assertions checked the migrator current-user guard, existing-table and sequence grants, role-specific default privileges, transaction wrapper, and absence of schema creation, role alteration, superuser grants, drops, or data deletion. | **PASS.** Static review only; SQL was not executed or sent to a database. |

No test ran Alembic `upgrade`, connected to Neon, modified a database, or changed
production settings.

## Remaining conditions and risks

1. **Render secrets are not populated or verified by this repository change.** Set
   `DATABASE_URL` to the `transactiq_app` pooled Neon URL and
   `MIGRATOR_DATABASE_URL` to the `transactiq_migrator` direct Neon URL. Both must use
   Neon-required TLS parameters. Do not paste secret values into source control.
2. **Apply the permission script outside this task.** Run it as
   `transactiq_migrator` before migrations and again after migrations. Its applicability
   depends on the stated roles and schema permissions existing in the target database.
3. **Avoid concurrent migration runners.** Alembic does not provide an explicit
   cross-process lock here. Use one controlled Render pre-deploy run and do not start a
   simultaneous manual run.
4. **No production migration was verified.** Once the above conditions are met, run the
   configured pre-deploy command and separately verify `alembic_version`, object
   ownership, runtime grants, and application connectivity. This report does not claim
   that any Neon migration succeeded.

## Exact production migration command

After the Render secrets are configured and the permission script has been applied:

```sh
cd /app && DATABASE_URL="$MIGRATOR_DATABASE_URL" alembic upgrade head
```

This command is configured as Render’s API `preDeployCommand`; it is not an API startup
command and was not executed during this task.
