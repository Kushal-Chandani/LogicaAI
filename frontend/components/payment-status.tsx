"use client";

import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

const POLL_MS = 2000;
const MAX_POLLS = 15;

/** Shown after Stripe checkout. Refreshes the page, which redirects once the webhook has granted credits. */
export function PaymentStatus() {
  const router = useRouter();
  const [polls, setPolls] = useState(0);
  const waiting = polls < MAX_POLLS;

  useEffect(() => {
    if (!waiting) {
      return;
    }
    const timer = setTimeout(() => {
      router.refresh();
      setPolls((count) => count + 1);
    }, POLL_MS);
    return () => clearTimeout(timer);
  }, [polls, waiting, router]);

  return (
    <p role="status" className="mt-4 border border-pine bg-paper px-4 py-3 text-sm text-pine">
      {waiting
        ? "Confirming your payment. This page opens the workspace automatically."
        : "Your payment is still being confirmed. Do not pay again; reload this page in a few minutes."}
    </p>
  );
}
