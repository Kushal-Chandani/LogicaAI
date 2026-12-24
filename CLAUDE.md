# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

LogicaAI is a planned AI deep research platform. Only Phase 1 (social login, paywall, coupon/Stripe credits, protected app shell) exists; the README lists the scope of Phases 2-5 (chat threads, agent loop, usage/cost tracking, PDF reports).

## Commands

Backend (run from `backend/`; settings load from `.env` in the current directory):

```powershell
python -m pip install -r requirements-dev.txt
python -m uvicorn app.main:app --reload --port 8000
python -m pytest
python -m pytest -m "not db"        # skip the Postgres container tests
python -m pytest tests/test_billing.py::test_redeem_coupon_rejects_wrong_code
```

Frontend (run from `frontend/`):

```powershell
npm install
npm run dev
npm run build
npm test                          # vitest run
npx vitest run tests/proxy.test.ts
npm run lint
npx tsc --noEmit
```

Forward Stripe webhooks locally:

```powershell
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

There is no migration tooling; SQL in `backend/supabase/migrations/` is run against the Supabase project by hand. Both apps need a `.env` created from their `.env.example`.

## Architecture

**Auth.** Supabase handles OAuth and the frontend keeps the session in cookies. `/auth/callback` exchanges the code and always redirects to `/paywall`. The frontend passes the Supabase access token to FastAPI as a bearer token; `get_current_user` in `backend/app/auth.py` validates it by calling Supabase's `/auth/v1/user` on every request, with no local JWT verification (`supabase_jwks_url` is unused).

**Access gating has two layers.** `frontend/proxy.ts` (Next 16's replacement for `middleware.ts`) only checks that a user is logged in for `/app` and `/paywall`. Entitlement is checked in the server components: `/app` and `/paywall` each call the backend's `GET /auth/session` and redirect to one another based on the result. That endpoint also upserts the profile and an inactive entitlement row. When the backend is down, `/app` redirects to `/paywall?backend=unavailable`. `/paywall?test=stripe` skips the redirect to `/app` so checkout can be tested on an unlocked account.

**Database access.** The backend has no ORM or Supabase SDK. `SupabaseRepository` calls PostgREST over `httpx` with the service role key, which bypasses RLS, so backend code must scope queries by user itself. All writes go through Postgres functions (`sync_profile`, `redeem_coupon`, `grant_payment_credits`) defined in the migration, so credit logic lives in SQL and changes to it need a new migration. They are `security definer` and take the user id as an argument, so any new one must revoke execute from `public, anon, authenticated` as `0002` does; Supabase otherwise exposes it to every client.

**Credits.** Each grant updates `entitlements` and appends to `credit_ledger` in one function call. Idempotency comes from unique constraints: `(user_id, coupon_code)` for coupons and `stripe_session_id` for payments, making webhook retries safe. The Stripe success redirect grants nothing; only the webhook does, and only for paid sessions. Until it arrives, `/paywall?payment=success` shows `PaymentStatus`, which refreshes the page until the entitlement is active. The webhook handler is mounted at both `/billing/webhook` and `/api/webhooks/stripe`.

The coupon is configured in two places that must agree: `LOGICAAI_COUPON_CODE` (checked first, compared to the uppercased input) and the `coupons` table row seeded by the migration. Coupon credits come from the table; payment credits come from `LOGICAAI_INITIAL_CREDITS` via Stripe session metadata.

## Testing

- `backend/tests/test_migrations.py` applies the real migrations to a Postgres container, with `supabase_stub.sql` standing in for Supabase's `auth` schema, roles and default grants. It skips silently when Docker is down, so check for skips after changing SQL.
- Frontend component tests opt in to jsdom with a `// @vitest-environment jsdom` first line; the rest run in Node.
- Importing `app.main` builds the app and needs all required settings present. `backend/tests/conftest.py` sets dummy values before importing it.
