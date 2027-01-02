.PHONY: up down logs test test-api test-web test-e2e lint migrate migrate-down db-reset gen-api brand seed-dev cleanup-tokens e2e
up:            ; docker compose up -d --build
down:          ; docker compose down
logs:          ; docker compose logs -f --tail=100
migrate:       ; docker compose exec api alembic upgrade head
migrate-down:  ; docker compose exec api alembic downgrade base
db-reset:      ; docker compose down -v && docker compose up -d --build
test-api:      ; docker compose exec api pytest -q --cov=app
test-web:      ; docker compose exec web npm test -- --run
test-e2e:      ; cd services/api && python -m pytest -q tests/e2e -m e2e --browser chromium --screenshot only-on-failure --output test-results/e2e
test:          test-api test-web
lint:          ; docker compose exec api ruff check . && docker compose exec web npm run lint
gen-api:       ; docker compose exec api python scripts/export_openapi.py && cd web && npx openapi-typescript ../services/api/openapi.json -o src/api/schema.d.ts
brand:         ; python scripts/prepare_brand_assets.py brand-source/TransactIQ_Shield_Logo.png web/public/brand
seed-dev:      ; docker compose exec api python /app/scripts/dev_seed.py
cleanup-tokens:; docker compose exec postgres psql -U transactiq -d transactiq -c "DELETE FROM refresh_tokens WHERE expires_at < now() - interval '7 days'; DELETE FROM email_tokens WHERE expires_at < now() - interval '7 days';"
e2e:           ; cd web && npx playwright test
