import { redirect } from "next/navigation";
import { PaymentStatus } from "@/components/payment-status";
import { PaywallActions } from "@/components/paywall-actions";
import { fetchBackendSession, hasCredits } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

export default async function PaywallPage({
  searchParams,
}: {
  searchParams: Promise<{ test?: string; backend?: string; payment?: string; buy?: string }>;
}) {
  const params = await searchParams;
  const forcePaywall = params.test === "stripe";
  const backendWasUnavailable = params.backend === "unavailable";
  const supabase = await createClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session) {
    redirect("/login");
  }

  const backendSession = await fetchBackendSession(session.access_token);
  if (
    backendSession.status === "ok" &&
    hasCredits(backendSession.data.entitlement) &&
    !forcePaywall &&
    !params.buy
  ) {
    redirect("/app");
  }

  return (
    <main className="min-h-screen bg-paper px-6 py-12">
      <section className="mx-auto max-w-3xl border border-line bg-white p-8">
        <p className="text-sm font-semibold uppercase tracking-[0.18em] text-signal">Paywall</p>
        <h1 className="mt-3 text-4xl font-semibold text-ink">Unlock LogicaAI</h1>
        <p className="mt-4 max-w-2xl leading-7 text-ink/70">
          Redeem the launch coupon or complete a `$5` Stripe test payment. Either path grants `5`
          access credits and opens the research workspace.
        </p>
        {forcePaywall ? (
          <p className="mt-4 border border-line bg-paper px-4 py-3 text-sm text-ink/70">
            Stripe test mode is active. You can test checkout even though this account already has access.
          </p>
        ) : null}
        {backendWasUnavailable || backendSession.status === "unavailable" ? (
          <p className="mt-4 border border-signal bg-paper px-4 py-3 text-sm text-signal">
            Backend is not reachable. Start FastAPI on port 8000, then refresh this page.
          </p>
        ) : null}
        {params.payment === "success" ? <PaymentStatus /> : null}
        {params.payment === "cancelled" ? (
          <p className="mt-4 border border-line bg-paper px-4 py-3 text-sm text-ink/70">
            Payment was cancelled. You have not been charged.
          </p>
        ) : null}
        <PaywallActions accessToken={session.access_token} />
      </section>
    </main>
  );
}
