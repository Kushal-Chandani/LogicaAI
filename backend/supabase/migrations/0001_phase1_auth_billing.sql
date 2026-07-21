create extension if not exists "pgcrypto";

create table if not exists public.profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  email text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.entitlements (
  user_id uuid primary key references auth.users(id) on delete cascade,
  credits integer not null default 0 check (credits >= 0),
  status text not null default 'inactive' check (status in ('inactive', 'active')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists public.coupons (
  code text primary key,
  credits integer not null check (credits > 0),
  active boolean not null default true,
  created_at timestamptz not null default now()
);

create table if not exists public.coupon_redemptions (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  coupon_code text not null references public.coupons(code),
  credits integer not null check (credits > 0),
  created_at timestamptz not null default now(),
  unique (user_id, coupon_code)
);

create table if not exists public.payments (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  stripe_session_id text not null unique,
  stripe_customer_id text,
  amount_total integer,
  currency text,
  credits integer not null check (credits > 0),
  created_at timestamptz not null default now()
);

create table if not exists public.credit_ledger (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  delta integer not null,
  reason text not null,
  reference_id text,
  created_at timestamptz not null default now()
);

insert into public.coupons (code, credits, active)
values ('SID_DRDROID', 5, true)
on conflict (code) do update set credits = excluded.credits, active = true;

alter table public.profiles enable row level security;
alter table public.entitlements enable row level security;
alter table public.coupons enable row level security;
alter table public.coupon_redemptions enable row level security;
alter table public.payments enable row level security;
alter table public.credit_ledger enable row level security;

create policy "profiles_select_own" on public.profiles for select using (auth.uid() = user_id);
create policy "entitlements_select_own" on public.entitlements for select using (auth.uid() = user_id);
create policy "coupon_redemptions_select_own" on public.coupon_redemptions for select using (auth.uid() = user_id);
create policy "payments_select_own" on public.payments for select using (auth.uid() = user_id);
create policy "credit_ledger_select_own" on public.credit_ledger for select using (auth.uid() = user_id);

create or replace function public.touch_updated_at()
returns trigger
language plpgsql
as $$
begin
  new.updated_at = now();
  return new;
end;
$$;

drop trigger if exists profiles_touch_updated_at on public.profiles;
create trigger profiles_touch_updated_at
before update on public.profiles
for each row execute function public.touch_updated_at();

drop trigger if exists entitlements_touch_updated_at on public.entitlements;
create trigger entitlements_touch_updated_at
before update on public.entitlements
for each row execute function public.touch_updated_at();

create or replace function public.sync_profile(p_user_id uuid, p_email text)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.profiles (user_id, email)
  values (p_user_id, p_email)
  on conflict (user_id) do update set email = excluded.email;

  insert into public.entitlements (user_id, credits, status)
  values (p_user_id, 0, 'inactive')
  on conflict (user_id) do nothing;

  return jsonb_build_object('user_id', p_user_id);
end;
$$;

create or replace function public.redeem_coupon(p_user_id uuid, p_code text)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
declare
  coupon_record public.coupons%rowtype;
begin
  select * into coupon_record
  from public.coupons
  where code = upper(trim(p_code)) and active = true;

  if not found then
    raise exception 'invalid_coupon' using errcode = 'P0001';
  end if;

  insert into public.coupon_redemptions (user_id, coupon_code, credits)
  values (p_user_id, coupon_record.code, coupon_record.credits);

  insert into public.credit_ledger (user_id, delta, reason, reference_id)
  values (p_user_id, coupon_record.credits, 'coupon', coupon_record.code);

  insert into public.entitlements (user_id, credits, status)
  values (p_user_id, coupon_record.credits, 'active')
  on conflict (user_id) do update
  set credits = public.entitlements.credits + excluded.credits,
      status = 'active';

  return jsonb_build_object('credits', coupon_record.credits, 'status', 'active');
exception
  when unique_violation then
    raise exception 'coupon_already_redeemed' using errcode = 'P0001';
end;
$$;

create or replace function public.grant_payment_credits(
  p_user_id uuid,
  p_stripe_session_id text,
  p_stripe_customer_id text,
  p_amount_total integer,
  p_currency text,
  p_credits integer
)
returns jsonb
language plpgsql
security definer
set search_path = public
as $$
begin
  insert into public.payments (
    user_id,
    stripe_session_id,
    stripe_customer_id,
    amount_total,
    currency,
    credits
  )
  values (
    p_user_id,
    p_stripe_session_id,
    p_stripe_customer_id,
    p_amount_total,
    p_currency,
    p_credits
  )
  on conflict (stripe_session_id) do nothing;

  if not found then
    return jsonb_build_object('credits', 0, 'status', 'already_processed');
  end if;

  insert into public.credit_ledger (user_id, delta, reason, reference_id)
  values (p_user_id, p_credits, 'stripe_payment', p_stripe_session_id);

  insert into public.entitlements (user_id, credits, status)
  values (p_user_id, p_credits, 'active')
  on conflict (user_id) do update
  set credits = public.entitlements.credits + excluded.credits,
      status = 'active';

  return jsonb_build_object('credits', p_credits, 'status', 'active');
end;
$$;
