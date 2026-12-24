-- The searches behind an answer: [{"query": text, "count": integer or null when it failed}]
alter table public.messages add column activity jsonb not null default '[]';

-- A report is a copy of the chat at one moment, so it stays the same when the chat
-- continues or is deleted. PDFs are rendered from it on download.
create table public.reports (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  thread_id uuid references public.threads(id) on delete set null,
  title text not null,
  -- [{"question": text, "answer": text, "sources": [{"id", "title", "url"}]}]
  sections jsonb not null,
  created_at timestamptz not null default now()
);

create index reports_user_idx on public.reports (user_id, created_at desc);
create index reports_thread_idx on public.reports (thread_id);
create index credit_ledger_user_idx on public.credit_ledger (user_id, created_at desc);

alter table public.reports enable row level security;
create policy "reports_select_own" on public.reports for select using (auth.uid() = user_id);
