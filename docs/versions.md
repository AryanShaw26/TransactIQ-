# Version 1 toolchain

The lockfiles are the source of truth for reproducible installs. Values below are the exact
versions currently locked; refresh this table whenever the lockfiles or container image change.

## Runtime and infrastructure

| Component | Version |
|---|---|
| Node.js (local environment checked) | 24.14.0 |
| Supported Node.js baseline | 20.19 LTS or newer |
| Python (local API checks) | 3.13.9 |
| Supported Python baseline | 3.12 |
| PostgreSQL Compose image | `postgres:16` |
| Redpanda Compose image | `docker.redpanda.com/redpandadata/redpanda:v24.3.1` |
| Redis Compose image | `redis:7-alpine` |
| Vite | 7.3.8 |

## Python dependencies

Runtime dependencies:

| Package | Locked version |
|---|---:|
| FastAPI | 0.168.1 |
| Uvicorn | 0.58.0 |
| Pydantic | 2.14.4 |
| pydantic-settings | 2.16.4 |
| email-validator | 2.4.0 |
| SQLAlchemy | 2.1.10 |
| Alembic | 1.20.1 |
| psycopg | 3.3.10 |
| argon2-cffi | 25.1.0 |
| PyJWT | 2.15.1 |
| zxcvbn | 4.5.0 |
| aiosmtplib | 5.1.3 |
| Jinja2 | 3.1.6 |
| structlog | 26.1.0 |
| confluent-kafka | 2.16.2 |
| redis | 8.2.1 |
| orjson | 3.13.0 |
| prometheus-client | 0.27.0 |

Development and test dependencies: pytest 9.2.0, pytest-asyncio 1.5.0,
pytest-cov 7.1.0, httpx 0.29.0, fakeredis 2.41.0, Ruff 0.17.7, mypy 2.5.0 and pip-audit 2.10.1.
The exact transitive dependency pins are in `services/api/requirements.txt` and
`services/api/requirements-dev.txt`.

## Web dependencies

Runtime: `@fontsource-variable/inter` 5.3.2, `@fontsource/jetbrains-mono` 5.3.1,
`@radix-ui/react-dialog` 1.3.5, `@radix-ui/react-select` 2.5.0,
`@radix-ui/react-tabs` 1.2.5, `@tanstack/react-query` 5.108.7, `clsx` 2.1.1,
`lucide-react` 0.460.0, `openapi-fetch` 0.13.8, `react` 18.3.1,
`react-dom` 18.3.1, `react-router-dom` 7.18.8, `recharts` 2.15.4,
`tailwind-merge` 2.6.2 and `zod` 4.6.7.

Development and test: `@eslint/js` 9.39.5, `@testing-library/jest-dom` 6.9.1,
`@testing-library/react` 16.3.3, `@testing-library/user-event` 14.6.15,
`@types/node` 26.6.12, `@types/react` 18.3.33, `@types/react-dom` 18.3.7,
`@vitejs/plugin-react` 4.7.0, autoprefixer 10.7.1, ESLint 9.39.5,
`eslint-plugin-react-hooks` 5.2.0, `eslint-plugin-react-refresh` 0.4.26,
jsdom 25.0.1, openapi-typescript 7.13.0, PostCSS 8.5.35, Prettier 3.10.3,
Tailwind CSS 3.4.19, TypeScript 5.9.3, typescript-eslint 8.76.0 and Vitest 5.1.2.
The lockfile is `web/package-lock.json`.
