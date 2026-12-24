# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

LogicaAI is an AI deep research platform. The README describes what each of its five build phases added.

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

**Access gating has two layers.** `frontend/proxy.ts` (Next 16's replacement for `middleware.ts`) only checks that a user is logged in for `/app` and `/paywall`. Entitlement is checked in the server components (`isUnlocked` opens `/app` even with zero credits; `hasCredits` decides whether `/paywall` redirects away): `/app` and `/paywall` each call the backend's `GET /auth/session` and redirect to one another based on the result. That endpoint also upserts the profile and an inactive entitlement row. When the backend is down, `/app` redirects to `/paywall?backend=unavailable`. `/paywall?test=stripe` skips the redirect to `/app` so checkout can be tested on an unlocked account.

**Database access.** The backend has no ORM or Supabase SDK. `SupabaseRepository` calls PostgREST over `httpx` with the service role key, which bypasses RLS, so backend code must scope queries by user itself. Everything touching credits goes through Postgres functions (`sync_profile`, `redeem_coupon`, `grant_payment_credits`, `spend_credit`, `refund_credit`), so credit logic lives in SQL and changes to it need a new migration. They are `security definer` and take the user id as an argument, so any new one must revoke execute from `public, anon, authenticated` as `0002` does; Supabase otherwise exposes it to every client.

**Credits.** Each grant updates `entitlements` and appends to `credit_ledger` in one function call. Idempotency comes from unique constraints: `(user_id, coupon_code)` for coupons and `stripe_session_id` for payments, making webhook retries safe. The Stripe success redirect grants nothing; only the webhook does, and only for paid sessions. Until it arrives, `/paywall?payment=success` shows `PaymentStatus`, which refreshes the page until the entitlement is active. The webhook handler is mounted at both `/billing/webhook` and `/api/webhooks/stripe`.

The coupon is configured in two places that must agree: `LOGICAAI_COUPON_CODE` (checked first, compared to the uppercased input) and the `coupons` table row seeded by the migration. Coupon credits come from the table; payment credits come from `LOGICAAI_INITIAL_CREDITS` via Stripe session metadata.

**Provider keys and outbound requests.** Users bring their own model API keys. `app/crypto.py` encrypts them with the user and provider as authenticated context, so a ciphertext only decrypts in its own row. `provider_keys` has RLS on and no policy, so clients cannot read it. Any request to a user-supplied URL must go through `net.public_client`, which resolves the host itself, refuses non-public addresses and connects to the checked IP. Saving a provider with a new base URL requires the key again, so a stored key is never sent somewhere new.

**Chat.** `messages` are ordered by `seq`, not `created_at`. A question and its answer are saved together, only once the model has answered, so stored history always alternates.

**Agent runs.** `POST /threads/{id}/messages` (`app/runs.py`) spends one credit, then starts a background task and streams its events as SSE. The task is separate from the response, so a run finishes and is saved even if the client disconnects. `_active_threads` allows one run per thread, but only within a single process. `app/agent.py` holds the loop and its limits; on the last allowed step it sends `tool_choice: "none"` to force an answer. Failed runs are refunded, except provider errors after a search: custom endpoints are user-controlled, so refunding those would give away free searches. Source numbers restart in every run, so citations are stripped from replayed answers.

**Model calls.** Both the agent and `/v1/chat/completions` (`app/openai_api.py`) call models through `Completions` in `app/completions.py`, which handles the per-user 24-hour cache, usage events and cost. Its bookkeeping errors are logged and never fail a call. `cost_usd` is null when the price is unknown; keep it distinct from zero. Costs are fixed when recorded, so later price changes do not alter them. `/v1` authenticates with LogicaAI API keys, stored as SHA-256 hashes, and returns errors in OpenAI's format.

**Reports.** `POST /threads/{id}/reports` copies the chat's questions, answers and sources into `reports.sections`; no model is called and no credit is spent. PDFs are not stored: `app/pdf.py` renders them from that copy on every download, with the bundled DejaVu fonts (no Chinese, Japanese, Korean or emoji glyphs).

## Testing

- `backend/tests/test_migrations.py` applies the real migrations to a Postgres container, with `supabase_stub.sql` standing in for Supabase's `auth` schema, roles and default grants. It skips silently when Docker is down, so check for skips after changing SQL.
- Frontend component tests opt in to jsdom with a `// @vitest-environment jsdom` first line; the rest run in Node.
- Importing `app.main` builds the app and needs all required settings present. `backend/tests/conftest.py` sets dummy values before importing it.
