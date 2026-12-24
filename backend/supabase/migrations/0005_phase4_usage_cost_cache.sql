-- cost_usd is null when the price of the model is unknown.
alter table public.usage_events
  add column cost_usd numeric(16, 10) check (cost_usd >= 0),
  add column cache_hit boolean not null default false;

create table public.model_prices (
  user_id uuid not null references auth.users(id) on delete cascade,
  provider text not null check (provider in ('custom', 'groq', 'openrouter', 'nvidia')),
  model text not null,
  -- US dollars per million tokens. Without a cached price, cached tokens cost the input price.
  input_price numeric(12, 6) not null check (input_price >= 0),
  output_price numeric(12, 6) not null check (output_price >= 0),
  cached_price numeric(12, 6) check (cached_price >= 0),
  primary key (user_id, provider, model)
);

create table public.response_cache (
  user_id uuid not null references auth.users(id) on delete cascade,
  request_hash text not null,
  response jsonb not null,
  created_at timestamptz not null default now(),
  primary key (user_id, request_hash)
);

create index response_cache_age_idx on public.response_cache (user_id, created_at);

create table public.api_keys (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  name text not null,
  key_hash text not null unique,
  key_hint text not null,
  created_at timestamptz not null default now()
);

create index api_keys_user_idx on public.api_keys (user_id);

alter table public.model_prices enable row level security;
alter table public.response_cache enable row level security;
alter table public.api_keys enable row level security;

-- response_cache and api_keys have no policy on purpose: only the backend may read them.
create policy "model_prices_select_own" on public.model_prices for select using (auth.uid() = user_id);

create function public.usage_summary(p_user_id uuid, p_thread_id uuid default null)
returns jsonb
language sql
stable
set search_path = public
as $$
  select jsonb_build_object(
    'model_calls', count(*) filter (where not cache_hit),
    'cache_hits', count(*) filter (where cache_hit),
    'input_tokens', coalesce(sum(input_tokens), 0),
    'output_tokens', coalesce(sum(output_tokens), 0),
    'cached_tokens', coalesce(sum(cached_tokens), 0),
    'cost_usd', coalesce(sum(cost_usd), 0),
    'unpriced_calls', count(*) filter (where cost_usd is null)
  )
  from public.usage_events
  where user_id = p_user_id and (p_thread_id is null or thread_id = p_thread_id);
$$;

revoke execute on function public.usage_summary(uuid, uuid) from public, anon, authenticated;
grant execute on function public.usage_summary(uuid, uuid) to service_role;
