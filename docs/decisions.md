# Decisions log

| ID | Date | Decision | Reason |
|---|---|---|---|
| D-001 | 2026-12-17 | Light theme (white, bright and light blue, minimalist) replaces the dark default in the source document | Product owner request |
| D-002 | 2026-12-17 | Additive routes: PATCH /v1/auth/me, POST /v1/auth/change-password, POST /v1/auth/resend-verification, GET /v1/alerts/{alert_id} | Profile, verification and alert detail needs |
| D-003 | 2026-12-17 | Additive table email_tokens | Storage for verification and reset tokens |
| D-004 | 2026-12-17 | Password-reset links expire in 60 minutes (RESET_TOKEN_MINUTES=60); email-verification links expire in 24 hours (VERIFY_TOKEN_HOURS=24) | Separate token purposes and lifetimes; reset links have a shorter exposure window |
| D-005 | 2026-12-17 | Additive users columns (is_active, failed_login_count, locked_until, last_login_at, password_changed_at, email_verified_at) | Lockout and session invalidation |
| D-006 | 2026-12-17 | Mock alert_id formula is unique across companies | Cross-tenant 404 test |
| D-007 | 2026-12-17 | Registration signs the new admin in immediately | Smoother demo |
| D-008 | 2026-12-17 | Frozen response shapes for analytics and system routes (PRD §5.5) | Appendix A names fields only |
| D-009 | 2026-12-17 | zxcvbn for password strength | No deny-list to maintain |
| D-010 | 2026-12-17 | openapi-fetch inside the single API client module | Typed calls |
| D-011 | 2026-12-17 | In-memory rate limiting in V1 | Redis arrives in V2 |
| D-012 | 2026-12-17 | Additive error code internal_error (HTTP 500) | A7 has no code for unexpected errors |
| D-013 | 2026-12-17 | Additive field decision_mix in GET /v1/analytics/summary | Dashboard donut needs decision counts |
| D-014 | 2026-12-17 | Five-role model: Platform Owner, Organization Admin, Department Manager, Employee and Finance User; Platform Owner is global and has no company tenant | Product-owner role hierarchy and platform-level company/licence control |
| D-015 | 2026-12-17 | Login sessions have a 24-hour absolute lifetime from successful login; refresh rotation never extends the deadline | Daily re-authentication and bounded session lifetime |
| D-016 | 2026-12-17 | Add company licence records and Platform Owner-only company/licence oversight, including revoke/reactivate operations; no billing in V1 | Platform Owner must inspect all companies/licences and control licence status |
| D-017 | 2026-12-19 | Retain existing V1 repository layout (`services/api`, `services/ingest`, `services/scorer`, `services/sinks`, `services/simulator`, `web/`) and add `packages/transactiq_core/` instead of moving code into `backend/` and `frontend/` | Per `tech_stack.md` §4, avoid restructuring working V1 code |
| D-018 | 2026-12-19 | Implement minimal live frontend wiring during Stage 2A-3 (Live pill, 3s auto-refresh, rules-only drawer, Attack Simulator, System Health) while keeping broad ML UI enhancements in Stage 2C | Per `implementation_guide.md` §4, needed to demonstrate live 2A decisions |
| D-019 | 2026-12-19 | Default `RAW_PARTITIONS=12` in `.env.example` and `scripts/init_topics.sh`; allow `RAW_PARTITIONS=6` for weak developer laptops (`txn.dlq` remains 3) | Matches `PRD.md` §2 and `tech_stack.md` §2 |
| D-020 | 2026-12-19 | Add nullable additive fields on `GET /v1/system/stats` (`review_threshold`, `block_threshold`, `heartbeat_age_s`, `stats_available`, `lag_available`) while keeping existing Appendix A fields unchanged | Needed by System Health UI (`design.md` §6) without inventing zeros for unavailable metrics |
| D-021 | 2026-12-28 | Move Compose `postgres` service behind the `localdb` profile and remove `postgres` from default `depends_on`; containers connect to host PostgreSQL 18 via `host.docker.internal` | Host-managed database survives Docker commands and avoids port 5432 conflicts |
| D-022 | 2026-12-28 | Add nginx `gateway` (`:8001`) in front of `api` (`expose: ["8001"]`, `--proxy-headers`) and run Alembic migrations as a single-run step outside API replica startup | Enables `--scale api=N` safely without port conflicts or concurrent migration races |
| D-023 | 2026-12-28 | Harden `redis` with `--requirepass`, `--appendonly yes`, `--maxmemory 256mb`, `--maxmemory-policy volatile-lru`, bound to `127.0.0.1:6379:6379`, and move rate limiting to Redis (failing closed with `503` for login when Redis is down; in-memory fallback strictly for `ENVIRONMENT=test`) | Shared rate limiting across API replicas and protected local Redis |
| D-024 | 2026-12-28 | Add tenant-scoped cache-aside helper (`cache:{company_id}:{ver}:...`) for `GET /v1/company/settings` (60s TTL) and `GET /v1/analytics/summary` (15s TTL), invalidated via `INCR cachever:{company_id}` on settings changes and alert reviews; degrades gracefully if Redis is unavailable; never caches tokens or hashes | Faster repeated reads with safe tenant isolation and no secret caching |
