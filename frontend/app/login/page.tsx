import { LoginButtons } from "@/components/login-buttons";

export default function LoginPage() {
  return (
    <main className="flex min-h-screen items-center justify-center bg-paper px-6">
      <section className="w-full max-w-md border border-line bg-white p-8">
        <p className="text-sm font-semibold uppercase tracking-[0.18em] text-signal">LogicaAI</p>
        <h1 className="mt-3 text-3xl font-semibold text-ink">Sign in to continue</h1>
        <p className="mt-3 text-sm leading-6 text-ink/65">
          Social login is required. Access unlocks after the paywall step.
        </p>
        <LoginButtons />
      </section>
    </main>
  );
}
