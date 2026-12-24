"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { api, errorMessage, type CreditChange } from "@/lib/api";

const REASONS: Record<string, string> = {
  coupon: "Coupon",
  stripe_payment: "Card payment",
  agent_run: "Question or API request",
  agent_run_refund: "Refund for a failed request",
};

export function BillingStatus({ credits }: { credits: number }) {
  const [history, setHistory] = useState<CreditChange[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<CreditChange[]>("/billing/history")
      .then(setHistory)
      .catch((cause) => setError(errorMessage(cause)));
  }, []);

  return (
    <section>
      <h2 className="text-xl font-semibold text-ink">Billing</h2>
      <p className="mt-2 text-sm text-ink/65">
        You have {credits} {credits === 1 ? "credit" : "credits"}. Each question costs one credit. Your model provider
        bills its own usage separately.
      </p>
      <Link
        href="/paywall?buy=credits"
        className="mt-4 inline-block border border-pine bg-pine px-4 py-2 text-sm text-white"
      >
        Buy credits
      </Link>
      {error ? (
        <p role="alert" className="mt-3 text-sm text-signal">
          {error}
        </p>
      ) : null}
      {history.length > 0 ? (
        <table className="mt-4 w-full border border-line bg-white text-left text-sm">
          <caption className="sr-only">Latest credit changes</caption>
          <thead className="border-b border-line text-ink/60">
            <tr>
              <th className="px-4 py-2 font-medium">Date</th>
              <th className="px-4 py-2 font-medium">Reason</th>
              <th className="px-4 py-2 text-right font-medium">Credits</th>
            </tr>
          </thead>
          <tbody>
            {history.map((change) => (
              <tr key={change.id}>
                <td className="px-4 py-2">{new Date(change.created_at).toLocaleString()}</td>
                <td className="px-4 py-2">{REASONS[change.reason] ?? change.reason}</td>
                <td className="px-4 py-2 text-right">{change.delta > 0 ? `+${change.delta}` : change.delta}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
