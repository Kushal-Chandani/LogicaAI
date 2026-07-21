# LogicaAI

LogicaAI is an AI-powered deep research platform that will combine agentic reasoning, web search, conversation history, report artifacts, and usage-based billing.

## Current Status

Phase 1 is complete and locally verified.

Implemented:

- `frontend/`: Next.js App Router, TypeScript, Tailwind UI.
- `backend/`: Python FastAPI API.
- Supabase social auth flow for GitHub/Google sign-in.
- Protected app routing.
- Paywall after login.
- Coupon unlock using `SID_DRDROID`.
- Stripe Checkout test payment flow for `$5`.
- Stripe webhook handling at both `/billing/webhook` and `/api/webhooks/stripe`.
- Credit grant flow where coupon or successful payment gives `5` credits.
- Supabase migration for profiles, entitlements, coupons, coupon redemptions, payments, and credit ledger.
- Local CORS support for `localhost:3000` and `127.0.0.1:3000`.
- Defensive frontend handling when the backend is temporarily unavailable.

Verified:

- Backend tests pass with `pytest`.
- Frontend tests pass with `vitest`.
- Frontend production build passes with `next build`.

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

For local Stripe webhook testing:

```powershell
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

## Phase 1 Review Flow

1. Run the Supabase migration in `backend/supabase/migrations/0001_phase1_auth_billing.sql`.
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

### Phase 2: Chat Threads and Model Key Management

- Add research workspace chat UI with sidebar, new chat button, thread list, message history, and provider selector.
- Add backend APIs for conversation threads and messages.
- Add encrypted user API key storage.
- Support OpenAI-compatible providers including custom endpoint, Groq, OpenRouter, and NVIDIA NIM.
- Preserve context within each thread by replaying stored messages.
- Add tests for thread ownership, message persistence, provider validation, and encrypted key storage.

### Phase 3: Deep Research Agent Loop

- Add an agent loop that can plan, call tools, inspect results, and continue until a final answer is ready.
- Add web search as the first tool, using Brave Search or another configured search provider.
- Stream intermediate agent steps to the frontend.
- Capture sources used in answers.
- Enforce auth and entitlement checks before agent execution.

### Phase 4: Usage, Cost, and Cache

- Track input, output, and cache tokens per model call.
- Compute chat cost based on the selected provider/model pricing.
- Add per-chat usage and cost stats.
- Add exact-request caching for repeated OpenAI-compatible calls.
- Add a LogicaAI OpenAI-compatible endpoint at `/v1/chat/completions`.

### Phase 5: PDF Reports and Polish

- Add report artifact generation from completed research chats.
- Generate server-side PDFs.
- Store report metadata and enforce artifact ownership.
- Polish the workspace UX for sources, tool activity, reports, billing status, and chat history.

## Notes

- `.env` files are intentionally ignored and should not be committed.
- Phase 1 treats credits as access credits. Provider usage cost tracking starts in Phase 4.
- Chrome extensions can cause React hydration warnings during local development if they inject attributes into the page.
