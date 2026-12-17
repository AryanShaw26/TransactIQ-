# TransactIQ — Architecture (Version 1)

## Context

```
┌──────────────────────────────┐
│ Browser — React SPA (:5173)  │  access JWT kept in memory only
│ typed API client (single)    │  refresh token = httpOnly cookie "tiq_refresh"
└──────────────┬───────────────┘
               │ HTTPS/JSON  (CORS allow-list, credentials for /v1/auth/*)
               ▼
┌──────────────────────────────────────────────────────────────────┐
│ api — FastAPI (:8001)                                            │
│  Middleware:  request-id → security headers → CORS → error format│
│  Routers:     health · auth · company · platform ·               │
│               transactions · alerts · analytics · system         │
│  Services:    auth · tokens · passwords · email · rate-limit     │
│  Data layer:  DataProvider  ┬ MockProvider (DATA_MODE=mock)  ◄── V1
│                             └ LiveProvider (DATA_MODE=live)  ◄── V2
│  Persistence: SQLAlchemy 2 (async) + psycopg 3 + Alembic         │
└───────────────┬───────────────────────────────┬──────────────────┘
                │ SQL                           │ SMTP
                ▼                               ▼
      ┌───────────────────┐            ┌──────────────────┐
      │ PostgreSQL 16     │            │ Mailpit          │
      │ (:5432)           │            │ SMTP :1025       │
      │ final schema,     │            │ UI   :8025       │
      │ V1 uses accounts  │            │ (dev mail only)  │
      └───────────────────┘            └──────────────────┘
```

## Authentication and Session Lifecycle

- **Access token**: HS256 JWT (15-minute life, capped by `session_exp`), stored in browser memory only.
- **Refresh token**: 256-bit opaque token stored as SHA-256 hash in `refresh_tokens`, sent via `HttpOnly; SameSite=Lax; Path=/v1/auth` cookie `tiq_refresh`.
- **Absolute session lifetime**: 24 hours from successful login (`session_expires_at`). Refresh rotation issues a new token in the same `family_id` with the same fixed `session_expires_at`.
- **Reuse detection**: Reusing an already-rotated token outside a 10-second grace window revokes the entire token family.
- **CSRF protection**: Cookie endpoints (`/v1/auth/refresh`, `/v1/auth/logout`) require `X-Requested-With: TransactIQ` and a valid `Origin`.

### Request flow

1. Login or registration returns a short-lived access token in the response body and sets the
   refresh cookie. The browser keeps the access token in module memory; it is never persisted in
   local or session storage.
2. The single typed API client attaches the bearer token to requests and sends cookies with
   credentials enabled. On an eligible `401`, concurrent requests share one refresh operation;
   a failed retry clears the in-memory token and redirects to login without looping.
3. The API validates token signature, issuer, audience, type and absolute session expiry, then
   loads the user and role from PostgreSQL. Organisation requests use the database-backed role
   and company membership; platform-owner routes have a separate authorization dependency.
4. Refresh stores only token hashes, rotates the token within its existing family and never
   extends the session deadline. Logout revokes that family. Verification and password-reset
   links use separate, expiring, single-use token records and never contain stored credentials.
