create table public.provider_keys (
  user_id uuid not null references auth.users(id) on delete cascade,
  provider text not null check (provider in ('custom', 'groq', 'openrouter', 'nvidia')),
  base_url text not null,
  model text not null,
  encrypted_key text not null,
  key_hint text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  primary key (user_id, provider)
);

create table public.threads (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  title text not null,
  provider text not null check (provider in ('custom', 'groq', 'openrouter', 'nvidia')),
  model text not null,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  unique (id, user_id)
);

create table public.messages (
  id uuid primary key default gen_random_uuid(),
  seq bigint generated always as identity,
  thread_id uuid not null,
  user_id uuid not null,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  created_at timestamptz not null default now(),
  -- A message can only belong to a thread of the same user.
  foreign key (thread_id, user_id) references public.threads(id, user_id) on delete cascade
);

create index threads_user_updated_idx on public.threads (user_id, updated_at desc);
create index messages_thread_seq_idx on public.messages (thread_id, seq);

alter table public.provider_keys enable row level security;
alter table public.threads enable row level security;
alter table public.messages enable row level security;

-- provider_keys has no policy on purpose: only the backend may read it, even encrypted.
create policy "threads_select_own" on public.threads for select using (auth.uid() = user_id);
create policy "messages_select_own" on public.messages for select using (auth.uid() = user_id);

create trigger provider_keys_touch_updated_at
before update on public.provider_keys
for each row execute function public.touch_updated_at();

create trigger threads_touch_updated_at
before update on public.threads
for each row execute function public.touch_updated_at();
