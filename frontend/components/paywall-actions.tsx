"use client";

import { useState } from "react";
import { backendUrl } from "@/lib/env";

export function PaywallActions({ accessToken }: { accessToken: string }) {
  const [coupon, setCoupon] = useState("SID_DRDROID");
  const [message, setMessage] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const redeemCoupon = async () => {
    setLoading(true);
    setMessage(null);
    let response: Response;
    try {
      response = await fetch(`${backendUrl}/billing/redeem-coupon`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${accessToken}`,
        },
        body: JSON.stringify({ code: coupon }),
      });
    } catch {
      setLoading(false);
      setMessage("Could not reach the backend. Confirm FastAPI is running on port 8000.");
      return;
    }
    setLoading(false);

    if (!response.ok) {
      const errorText = await response.text();
      setMessage(errorText || "Coupon could not be redeemed.");
      return;
    }
    window.location.href = "/app";
  };

  const startCheckout = async () => {
    setLoading(true);
    setMessage(null);
    let response: Response;
    try {
      response = await fetch(`${backendUrl}/billing/create-checkout-session`, {
        method: "POST",
        headers: { Authorization: `Bearer ${accessToken}` },
      });
    } catch {
      setLoading(false);
      setMessage("Could not reach the backend. Confirm FastAPI is running on port 8000.");
      return;
    }
    setLoading(false);

    if (!response.ok) {
      const errorText = await response.text();
      setMessage(errorText || "Checkout could not be started.");
      return;
    }
    const data = (await response.json()) as { checkout_url: string };
    window.location.href = data.checkout_url;
  };

  return (
    <div className="mt-8 grid gap-6 md:grid-cols-2">
      <div className="border border-line p-5">
        <h2 className="text-lg font-semibold text-ink">Coupon</h2>
        <input
          value={coupon}
          onChange={(event) => setCoupon(event.target.value)}
          className="mt-4 w-full border border-line px-3 py-3 text-sm outline-none focus:border-ink"
          aria-label="Coupon code"
        />
        <button
          onClick={redeemCoupon}
          disabled={loading}
          className="mt-3 w-full border border-pine bg-pine px-4 py-3 text-sm font-medium text-white disabled:opacity-60"
        >
          Redeem coupon
        </button>
      </div>
      <div className="border border-line p-5">
        <h2 className="text-lg font-semibold text-ink">Card payment</h2>
        <p className="mt-4 min-h-12 text-sm leading-6 text-ink/65">
          Use Stripe test mode to pay `$5` and grant the same `5` credits.
        </p>
        <button
          onClick={startCheckout}
          disabled={loading}
          className="mt-3 w-full border border-ink bg-ink px-4 py-3 text-sm font-medium text-white disabled:opacity-60"
        >
          Pay `$5`
        </button>
      </div>
      {message ? <p className="md:col-span-2 text-sm text-signal">{message}</p> : null}
    </div>
  );
}
