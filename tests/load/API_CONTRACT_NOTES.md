# TransactIQ Local API Contract Notes

- Target: local Nginx gateway `http://localhost:8001`, forwarding to FastAPI.
- Direct ingestion: `http://localhost:8000/v1/transactions`.
- Health: `GET /health` on both gateway and ingestion.
- Ingestion authentication: `X-API-Key: <dedicated local key>`.
- Ingestion success: HTTP `202`, JSON `{status, accepted, txn_ids}`.
- Ingestion payload: extra fields forbidden; required UUID `txn_id`, employee/vendor/category/amount/occurred_at; optional tenant is derived from API key and must match if supplied.
- Transaction retrieval: authenticated `GET /v1/transactions/{txn_id}` through gateway.
- Authentication: browser/API login `POST /v1/auth/login` returns `access_token`; bearer auth is required for retrieval.
- Transaction list: authenticated `GET /v1/transactions?limit=...&cursor=...&from=...&to=...&search=...&decision=...&category=...`.
- Alert list: authenticated `GET /v1/alerts?status=OPEN&limit=...`.
- Dashboard summary: authenticated `GET /v1/analytics/summary?window=24h`.
- System stats: authenticated `GET /v1/system/stats`.
- Scoring is rules-only in the current local environment; HTTP 202 means accepted, not scored or persisted.
- Terminal verification: poll transaction retrieval until the transaction exists and `model_version == "rules-only"`.
