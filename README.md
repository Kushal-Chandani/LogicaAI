# LogicaAI

LogicaAI is an AI-powered deep research platform. You ask a question, an agent searches the web and writes an answer with sources, and you can save the result as a PDF report. It uses your own model provider key, tracks tokens and cost per chat, and sells access through credits.

- `frontend/`: Next.js App Router, TypeScript, Tailwind.
- `backend/`: Python, FastAPI.
- Supabase for login and the database, Stripe for payments, Brave Search for web search.

## Status

All five planned phases are built and covered by automated tests that use stand-ins for the outside services. Real GitHub/Google login, Stripe checkout, model providers, and Brave Search still need a check with real keys. The [review flow](#review-flow) covers that.

| Phase | What it added |
| --- | --- |
| [1](#phase-1-login-paywall-and-credits) | Login, paywall, coupon and card payments, credits |
| [2](#phase-2-chat-threads-and-provider-keys) | Chat threads, message history, encrypted provider keys |
| [3](#phase-3-deep-research-agent) | Research agent with web search, live progress, and sources |
| [4](#phase-4-usage-cost-and-cache) | Token and cost tracking, response cache, OpenAI-compatible API |
| [5](#phase-5-pdf-reports-and-workspace-polish) | PDF reports, billing status, and a more complete workspace |

## What Was Built

### Phase 1: Login, Paywall and Credits

Users sign in, unlock the app, and receive credits.

- Social login with GitHub and Google through Supabase. `/app` and `/paywall` need a login.
- A paywall after login. The coupon `SID_DRDROID` or a `$5` Stripe payment gives `5` credits and opens the app.
- Stripe webhooks at `/billing/webhook` and `/api/webhooks/stripe`. Credits are granted only for paid sessions, and a repeated webhook never grants them twice.
- After checkout, the paywall shows that the payment is being confirmed and opens the app once credits arrive.
- Every credit change is recorded in a ledger. Only the backend may call the database functions that change credits.
- Clear messages when the backend is unavailable.

### Phase 2: Chat Threads and Provider Keys

The app became a chat workspace that uses the user's own model account.

- Threads with stored messages, a sidebar, and a provider and model choice for each chat.
- Support for Groq, OpenRouter, NVIDIA NIM, and custom OpenAI-compatible endpoints.
- Provider keys are encrypted with AES-256-GCM and never returned by the API.
- Each thread sends its stored messages along with a new question, so follow-up questions keep their context.
- Custom endpoints must be public HTTPS addresses. The backend checks the address on every connection, so it cannot be used to reach internal systems.

### Phase 3: Deep Research Agent

Questions are answered by an agent that can look things up.

- The agent searches the web with Brave Search until it can answer. Without `BRAVE_API_KEY`, it answers from the model's own knowledge.
- Its steps stream to the workspace while it works. A run finishes and is saved even if the browser disconnects.
- Answers cite their sources, and only cited sources are stored.
- One question costs one credit. A failed run is refunded, unless it had already searched the web.
- Each run is limited to 8 model calls, 12 searches, 5 minutes, and about 200,000 tokens.
- Token usage is recorded for every model call.

### Phase 4: Usage, Cost and Cache

Users can see what their research costs, and can use LogicaAI from other apps.

- Each chat shows its input, cached, and output tokens and its cost.
- Costs use the model prices entered in Settings. OpenRouter reports its own costs. A cost without a known price is shown as unknown, not as zero.
- Identical model requests from the same user are answered from a cache for 24 hours.
- An [OpenAI-compatible API](#openai-compatible-api) at `/v1/chat/completions`, with its own API keys. Only a hash of each key is stored.

### Phase 5: PDF Reports and Workspace Polish

Finished research can be kept and shared, and the workspace shows more of what happened.

- Any finished chat can be turned into a PDF report with its questions, answers, and linked sources. This costs no credit and does not call the model.
- A report is a copy of the chat at that moment. It stays the same when the chat continues or is deleted.
- PDFs are created on the server when they are downloaded. Users can only list, download, and delete their own reports.
- Citations in answers link to their sources, and each answer keeps the list of searches behind it.
- Chats can be renamed and filtered.
- Settings shows the credit balance and the latest credit changes, and users can buy more credits at any time.

Report PDFs support Latin, Greek, and Cyrillic text. Chinese, Japanese, Korean, and emoji characters appear as empty boxes.

## Setup

You need a recent Node.js 22 or 24, Python 3.12, and these services:

- A Supabase project with GitHub and/or Google login enabled, and this redirect URL:

```text
http://localhost:3000/auth/callback
```

- For GitHub login, this callback URL in the GitHub OAuth app:

```text
https://<your-supabase-project>.supabase.co/auth/v1/callback
```

- A Stripe test-mode account with a `$5` price and a webhook secret.
- Optional: a Brave Search API key.

Then:

1. Run every file in `backend/supabase/migrations/` in the Supabase SQL editor, in order. Do not skip `0002_restrict_rpc_execute.sql`: without it, anyone with the public anon key can grant themselves credits.
2. Create `backend/.env` and `frontend/.env` from the `.env.example` file next to each.
3. Set `LOGICAAI_ENCRYPTION_KEY` in `backend/.env`. The example file has a command to generate it. Keep it safe: stored provider keys cannot be read without it.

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

Stripe webhooks:

```powershell
stripe listen --forward-to localhost:8000/api/webhooks/stripe
```

The app runs at `http://localhost:3000`, and the backend health check is at `http://localhost:8000/health`.

## Tests

The tests need no `.env` files or accounts.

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

The database tests run the real migrations in a Postgres container. They are skipped when Docker is not running.

## Review Flow

Checks each phase with real services:

1. Sign in with GitHub or Google. You land on `/paywall`.
2. Redeem `SID_DRDROID`. The app opens with `Credits: 5`.
3. Open Settings and add a provider key and model.
4. Ask a question that needs current information. The searches appear while the agent works, and the answer links its sources.
5. Ask a follow-up question. The answer uses the context of the first one.
6. Add the model's price in Settings and ask again. The chat shows its cost.
7. Choose "Create PDF report". The report downloads and is listed under Reports.
8. Create a LogicaAI API key in Settings and send the request below.
9. Choose "Buy credits" in Settings and pay with the Stripe test card `4242 4242 4242 4242`. The credits are added once the Stripe webhook arrives; reload the app to see them.

## OpenAI-Compatible API

Create a key under Settings, then use it from any OpenAI-compatible client. Models are written as `provider/model`, where the provider is `groq`, `openrouter`, `nvidia`, or `custom`:

```bash
curl http://localhost:8000/v1/chat/completions \
  -H "Authorization: Bearer lgai_your_key" \
  -H "Content-Type: application/json" \
  -d '{"model": "groq/your-model", "messages": [{"role": "user", "content": "Hello"}]}'
```

- Requests go straight to your provider, without the research agent.
- A request costs one credit. Failed requests are refunded, and cached ones are free.
- The `X-LogicaAI-Cache` response header is `hit` or `miss`. Send `Cache-Control: no-cache` to skip the cache.
- With `"stream": true` the answer arrives in stream format, but only once it is complete.

## Notes

- `.env` files are ignored by Git and should not be committed.
- Credits pay for research runs and API requests. The model provider bills its usage to the user's own account.
- Run the backend as a single process. The check that a chat answers one question at a time is kept in memory.
- Chrome extensions can cause React hydration warnings during local development if they inject attributes into the page.
- The report fonts in `backend/app/fonts/` are DejaVu Sans, under the license in that folder.
