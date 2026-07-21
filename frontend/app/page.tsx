import Link from "next/link";

export default function HomePage() {
  return (
    <main className="min-h-screen bg-paper">
      <section className="mx-auto flex min-h-screen max-w-5xl flex-col justify-center px-6 py-16">
        <p className="text-sm font-semibold uppercase tracking-[0.18em] text-signal">LogicaAI</p>
        <h1 className="mt-4 max-w-3xl text-5xl font-semibold leading-tight text-ink">
          Deep research chat with billing built in from day one.
        </h1>
        <p className="mt-5 max-w-2xl text-lg leading-8 text-ink/70">
          Phase 1 delivers social login, a required paywall, coupon access, Stripe test payments, and
          a protected workspace shell ready for the research agent.
        </p>
        <div className="mt-8 flex gap-3">
          <Link href="/login" className="border border-ink bg-ink px-5 py-3 text-sm font-medium text-white">
            Sign in
          </Link>
          <Link href="/paywall" className="border border-line px-5 py-3 text-sm font-medium text-ink">
            Open paywall
          </Link>
        </div>
      </section>
    </main>
  );
}
