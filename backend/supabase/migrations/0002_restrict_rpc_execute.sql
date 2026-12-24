-- These functions are SECURITY DEFINER and take the user id as an argument, so
-- anyone able to execute them can grant credits to any account. Supabase exposes
-- public functions over PostgREST and grants EXECUTE to anon and authenticated by
-- default. Only the backend, using the service role key, may call them.

revoke execute on function public.sync_profile(uuid, text) from public, anon, authenticated;
revoke execute on function public.redeem_coupon(uuid, text) from public, anon, authenticated;
revoke execute on function public.grant_payment_credits(uuid, text, text, integer, text, integer) from public, anon, authenticated;

grant execute on function public.sync_profile(uuid, text) to service_role;
grant execute on function public.redeem_coupon(uuid, text) to service_role;
grant execute on function public.grant_payment_credits(uuid, text, text, integer, text, integer) to service_role;
