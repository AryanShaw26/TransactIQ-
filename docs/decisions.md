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
