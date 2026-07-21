"use client";

import { createClient } from "@/lib/supabase/client";

export function LoginButtons() {
  const signIn = async (provider: "github" | "google") => {
    const supabase = createClient();
    await supabase.auth.signInWithOAuth({
      provider,
      options: {
        redirectTo: `${window.location.origin}/auth/callback`,
      },
    });
  };

  return (
    <div className="mt-8 grid gap-3">
      <button
        className="border border-ink bg-ink px-4 py-3 text-sm font-medium text-white"
        onClick={() => signIn("github")}
      >
        Continue with GitHub
      </button>
      <button
        className="border border-line bg-white px-4 py-3 text-sm font-medium text-ink"
        onClick={() => signIn("google")}
      >
        Continue with Google
      </button>
    </div>
  );
}
