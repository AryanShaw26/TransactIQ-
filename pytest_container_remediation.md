# TransactIQ --- Fix Containerized Pytest Collection

## Objective

Fix the four pytest collection errors reported by the local API
container, then verify that pytest collection and execution work
reliably inside Docker.

The previous report recorded: - Host pytest: 51 passed. - Container
command `docker compose exec api pytest --collect-only -q`: 4 collection
errors. - Affected test modules calculate `ROOT` using
`Path(__file__).resolve().parents[3]`. - The API container exposes
`/app/services/api`, so the expected repository-root parent is
unavailable.

**This task is limited to test infrastructure and path resolution. Do
not change application behavior, fraud rules, scoring, thresholds,
database schema, migrations, API contracts, or production
configuration.**

## 1. Safety rules

1.  Work only in the local repository and local Docker Compose
    environment.
2.  Inspect the current repository state and the existing
    `pytest_report.md` before editing.
3.  Do not touch production infrastructure or external databases.
4.  Do not run destructive Docker or database commands. Never use
    `docker compose down -v`, delete volumes, reset databases, or
    downgrade migrations.
5.  Do not print secrets or complete connection strings.
6.  Do not weaken assertions, skip tests, mark tests xfail, or suppress
    collection errors to obtain a green result.
7.  Keep changes minimal and limited to pytest configuration, test path
    calculation, or Docker test-mount configuration.
8.  Preserve existing host test behavior.
9.  Do not modify fraud rules or application source files unless a
    test-only import-path fix genuinely requires a narrowly scoped
    adjustment. Explain any such adjustment before making it.
10. Do not commit or push changes.

## 2. Inspect before changing

From the repository root:

-   Record Git branch, commit, and `git status --short`.

-   Inspect `pytest_report.md`.

-   Inspect the four affected test modules and locate every `ROOT`
    calculation.

-   Inspect `docker-compose.yml` and the API service's `volumes`,
    `working_dir`, `build`, and command settings.

-   Inspect `services/api/Dockerfile`.

-   Inspect `pytest.ini`, `pyproject.toml`, `conftest.py`, and test
    import patterns.

-   Determine the actual container paths with safe commands such as:

    ``` bash
    docker compose ps
    docker compose exec api pwd
    docker compose exec api sh -lc 'find /app -maxdepth 4 -type d | sort | head -200'
    ```

-   Do not dump environment variables.

Identify why `Path(__file__).resolve().parents[3]` fails in the current
container and what repository layout the tests expect.

## 3. Choose the smallest correct fix

Evaluate these options in order:

### Option A --- Correct test root calculation

If the tests are intended to work both on the host and inside the
container, replace brittle fixed-parent assumptions with a robust
repository-root discovery approach.

For example, find the nearest ancestor containing a stable repository
marker such as `docker-compose.yml`, `pyproject.toml`, or a known
project directory. Use a marker that actually exists in this repository
and avoid ambiguous matches.

Prefer a shared test helper or `conftest.py` helper if that reduces
duplication without introducing import-order problems.

### Option B --- Correct the container test mount

If tests genuinely require repository-root-relative files and the
intended container layout should include the repository root, adjust
only the API service's test/development mount or working directory as
needed.

Before changing mounts, check that: - Docker build context remains
correct. - Application imports and startup commands remain valid. -
Existing service paths are not broken. - The change does not mount
secrets or unrelated host directories. - The mount is appropriate for
local development and does not accidentally become a production runtime
requirement.

### Option C --- Pytest configuration

Use `pytest.ini` or `pyproject.toml` only for import-path/configuration
issues that can be solved cleanly there. Do not use `pythonpath` as a
workaround for filesystem paths that the tests actually read.

Do not introduce multiple competing root-resolution mechanisms.

## 4. Implement and verify

After selecting the minimal fix:

1.  Explain briefly which files will change and why.

2.  Make the change.

3.  Rebuild the API image only if Dockerfile/build configuration
    changed:

    ``` bash
    docker compose build api
    ```

4.  Recreate/restart only the necessary API service using a
    non-destructive command.

5.  Confirm the API is healthy.

6.  Run collection inside the container:

    ``` bash
    docker compose exec api pytest --collect-only -q
    ```

7.  Confirm all 51 tests collect with zero collection errors.

8.  Run the complete suite inside the container:

    ``` bash
    docker compose exec api pytest -q
    ```

9.  Run the host suite again from the same location/command used
    previously:

    ``` bash
    python -m pytest -q
    ```

    Use the repository's actual documented host command and working
    directory if different.

10. Confirm the API health endpoint and local application stack remain
    healthy.

11. Review `git diff --check` and `git diff` to ensure only intended
    test-infrastructure files changed.

12. Confirm no fraud rule, threshold, application API, schema,
    migration, or production configuration was modified.

If a test fails for a reason unrelated to collection, do not conceal it.
Diagnose and report it separately.

## 5. Update the report

Update `pytest_report.md` with a clearly dated addendum titled:

`Containerized Pytest Collection Remediation`

Include: - Original root cause. - Files changed and exact nature of each
change. - Why the selected fix is appropriate. - Container collection
count and errors. - Container pytest result counts and duration. - Host
regression result counts and duration. - API/Compose health
verification. - `git diff --check` result. - Confirmation that fraud
rules and application behavior were not changed. - Any remaining
limitation.

Do not overwrite or erase the historical results. Preserve the original
report and append the remediation addendum.

## 6. Completion criteria

Mark the remediation **PASS** only if: - All 51 tests collect inside the
API container with zero collection errors. - All 51 tests pass inside
the container. - The host pytest suite still passes. - The API and local
Compose stack remain healthy. - Only intended test-infrastructure files
changed.

If the container suite cannot be run safely or a required dependency is
unavailable, report **BLOCKED** with evidence.

If tests collect but application tests fail, report **FAIL** or **PASS
WITH TEST FAILURES** as appropriate. Never call the remediation complete
merely because collection succeeds.

## 7. Final response

At completion, summarize: - Root cause. - Files changed. - Container
collection result. - Container pytest result. - Host regression
result. - Whether the remediation passed. - Any remaining issues.

Do not start frontend Playwright testing as part of this task. That will
be a separate next phase after this remediation is verified.
