# LogicaAI

LogicaAI is an AI-powered deep research platform that will combine agentic reasoning, web search, conversation history, report artifacts, and usage-based billing.

## Current Status

Phases 1 to 3 are complete and covered by automated tests.

Implemented:

- `frontend/`: Next.js App Router, TypeScript, Tailwind UI.
- `backend/`: Python FastAPI API.
- Supabase social auth flow for GitHub/Google sign-in.
- Protected app routing.
- Paywall after login.
- Coupon unlock using `SID_DRDROID`.
- Stripe Checkout test payment flow for `$5`.
- Stripe webhook handling at both `/billing/webhook` and `/api/webhooks/stripe`.
- Processing state on the paywall while a payment is being confirmed.
- Credit grant flow where coupon or successful payment gives `5` credits.
- Supabase migration for profiles, entitlements, coupons, coupon redemptions, payments, and credit ledger.
- Local CORS support for `localhost:3000` and `127.0.0.1:3000`.
- Defensive frontend handling when the backend is temporarily unavailable.

Phase 2, chat threads and provider keys:

- Research workspace with thread list, message history, and provider and model selection.
- Bring your own key for Groq, OpenRouter, NVIDIA NIM, or a custom OpenAI-compatible endpoint. Keys are encrypted with AES-256-GCM and never returned by the API.
- Each thread replays its stored messages to the model, so follow-up questions keep their context.
- Custom endpoints must be public HTTPS addresses. The backend checks the address on every connection.

Phase 3, deep research agent:

- The agent searches the web with Brave Search until it can answer. Without `BRAVE_API_KEY` it answers from the model's own knowledge.
- Steps stream to the workspace while it works, and answers link the sources they cite.
- One question costs one credit. A failed run is refunded, unless it had already searched the web.
- Each run is limited to 8 model calls, 12 searches, 5 minutes, and about 200,000 tokens.
- Input, output, and cached tokens are recorded for every model call.

Verified by automated checks:

- Backend: auth, billing, signed Stripe webhooks, threads, agent runs and their limits, provider keys, blocked internal addresses and the Supabase repository layer, with external services faked.
- Database: all migrations on a real Postgres, covering coupon and payment idempotency, credit spending and refunds, row-level security and function permissions.
- Frontend: route protection, page redirects, OAuth callback, login, paywall and workspace components.
- Lint, type check and production build.

Real GitHub/Google login and a real Stripe checkout are not automated. Check them with the review flow below.

## Local Development

Backend:

```powershell
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

Frontend:

```powershell
cd frontend
npm install
npm run dev
```

Tests:

```powershell
cd backend
python -m pip install -r requirements-dev.txt
python -m pytest
```

```powershell
cd frontend
npm test
npm run lint
npx tsc --noEmit
```

The database tests start a Postgres container and are skipped when Docker is not running.

Open:

```text
http://localhost:3000
```

Backend health check:

```text
http://localhost:8000/health
```

## Required Setup

Create local env files from the examples:

- `backend/.env`
- `frontend/.env`

`LOGICAAI_ENCRYPTION_KEY` in `backend/.env` must be a base64-encoded 32-byte key; `backend/.env.example` has a command to generate one. Keep it safe: stored provider keys cannot be read without it.

Required services:

- Supabase project with GitHub and/or Google auth enabled.
- Supabase redirect URL:

```text
http://localhost:3000/auth/callback
```

- GitHub OAuth callback URL, if using GitHub:

```text
https://<your-supabase-project>.supabase.co/auth/v1/callback
```

- Stripe test-mode account with a `$5` price.
- Stripe webhook secret configured in `backend/.env`.
- Optional: a Brave Search API key, for web search.

For local Stripe webhook testing:

```powershell
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

## Phase 1 Review Flow

1. Run the Supabase migrations in `backend/supabase/migrations/` in order. `0002_restrict_rpc_execute.sql` is required: without it, anyone with the public anon key can grant themselves credits.
2. Start the backend and frontend.
3. Sign in with GitHub or Google.
4. Confirm the user lands on `/paywall`.
5. Redeem:

```text
SID_DRDROID
```

6. Confirm the user reaches `/app` and sees `Credits: 5`.
7. To test Stripe after already unlocking the account, open:

```text
http://localhost:3000/paywall?test=stripe
```

## Coming Next

### Phase 4: Usage, Cost, and Cache

- Compute chat cost from the recorded tokens, based on the selected provider/model pricing.
- Add per-chat usage and cost stats.
- Add exact-request caching for repeated OpenAI-compatible calls, scoped per user.
- Add a LogicaAI OpenAI-compatible endpoint at `/v1/chat/completions`, authenticated with LogicaAI API keys because Supabase tokens expire quickly.

### Phase 5: PDF Reports and Polish

- Add report artifact generation from completed research chats.
- Generate server-side PDFs.
- Store report metadata and enforce artifact ownership.
- Polish the workspace UX for sources, tool activity, reports, billing status, and chat history.

## Notes

- `.env` files are intentionally ignored and should not be committed.
- Credits pay for research runs. Model usage is billed by the provider to the user's own API key.
- Chrome extensions can cause React hydration warnings during local development if they inject attributes into the page.
