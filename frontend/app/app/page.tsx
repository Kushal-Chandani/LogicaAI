import { redirect } from "next/navigation";
import { fetchBackendSession, hasActiveEntitlement } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

export default async function AppPage() {
  const supabase = await createClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session) {
    redirect("/login");
  }

  const backendSession = await fetchBackendSession(session.access_token);
  if (backendSession.status !== "ok") {
    redirect("/paywall?backend=unavailable");
  }

  if (!hasActiveEntitlement(backendSession.data.entitlement)) {
    redirect("/paywall");
  }

  return (
    <main className="min-h-screen bg-paper">
      <div className="grid min-h-screen lg:grid-cols-[280px_1fr]">
        <aside className="border-r border-line bg-white p-6">
          <p className="text-sm font-semibold uppercase tracking-[0.18em] text-signal">LogicaAI</p>
          <button className="mt-8 w-full border border-ink bg-ink px-4 py-3 text-left text-sm font-medium text-white">
            New chat
          </button>
          <div className="mt-8 text-sm text-ink/60">Phase 2 will add conversation threads here.</div>
        </aside>
        <section className="flex flex-col p-6">
          <header className="flex items-center justify-between border-b border-line pb-4">
            <div>
              <h1 className="text-2xl font-semibold text-ink">Research workspace</h1>
              <p className="mt-1 text-sm text-ink/60">
                Credits: {backendSession.data.entitlement.credits}
              </p>
            </div>
          </header>
          <div className="flex flex-1 items-center justify-center">
            <div className="max-w-xl text-center">
              <h2 className="text-3xl font-semibold text-ink">Phase 1 is unlocked</h2>
              <p className="mt-3 leading-7 text-ink/65">
                Auth, paywall, coupon redemption, Stripe checkout, and protected routing are ready for review.
              </p>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
