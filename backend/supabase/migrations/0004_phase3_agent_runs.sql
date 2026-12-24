alter table public.messages add column sources jsonb not null default '[]';

create table public.usage_events (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  thread_id uuid references public.threads(id) on delete set null,
  run_id uuid not null,
  provider text not null,
  model text not null,
  input_tokens integer not null check (input_tokens >= 0),
  output_tokens integer not null check (output_tokens >= 0),
  cached_tokens integer not null check (cached_tokens >= 0),
  created_at timestamptz not null default now()
);

create index usage_events_thread_idx on public.usage_events (thread_id);
create index usage_events_user_idx on public.usage_events (user_id, created_at desc);

alter table public.usage_events enable row level security;
create policy "usage_events_select_own" on public.usage_events for select using (auth.uid() = user_id);

-- A run is charged at most once and refunded at most once.
create unique index credit_ledger_run_idx on public.credit_ledger (user_id, reason, reference_id)
where reason in ('agent_run', 'agent_run_refund');

create function public.spend_credit(p_user_id uuid, p_run_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  remaining integer;
begin
  -- A single UPDATE, so concurrent runs cannot spend the same credit.
  update public.entitlements
  set credits = credits - 1
  where user_id = p_user_id and status = 'active' and credits > 0
  returning credits into remaining;

  if not found then
    return jsonb_build_object('spent', false, 'credits', 0);
  end if;

  insert into public.credit_ledger (user_id, delta, reason, reference_id)
  values (p_user_id, -1, 'agent_run', p_run_id::text);

  return jsonb_build_object('spent', true, 'credits', remaining);
end;
$$;

create function public.refund_credit(p_user_id uuid, p_run_id uuid)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  remaining integer;
begin
  insert into public.credit_ledger (user_id, delta, reason, reference_id)
  select user_id, 1, 'agent_run_refund', reference_id
  from public.credit_ledger
  where user_id = p_user_id and reason = 'agent_run' and reference_id = p_run_id::text
  on conflict do nothing;

  if found then
    update public.entitlements set credits = credits + 1 where user_id = p_user_id;
  end if;

  select credits into remaining from public.entitlements where user_id = p_user_id;
  return jsonb_build_object('credits', coalesce(remaining, 0));
end;
$$;

revoke execute on function public.spend_credit(uuid, uuid) from public, anon, authenticated;
revoke execute on function public.refund_credit(uuid, uuid) from public, anon, authenticated;
grant execute on function public.spend_credit(uuid, uuid) to service_role;
grant execute on function public.refund_credit(uuid, uuid) to service_role;
