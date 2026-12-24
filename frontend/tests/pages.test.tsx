import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import AppPage from "@/app/app/page";
import PaywallPage from "@/app/paywall/page";
import PaywellTypoPage from "@/app/paywell/page";

const { getSession, fetchBackendSession } = vi.hoisted(() => ({
  getSession: vi.fn(),
  fetchBackendSession: vi.fn(),
}));

vi.mock("@/lib/supabase/server", () => ({ createClient: async () => ({ auth: { getSession } }) }));
vi.mock("@/lib/session", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/session")>()),
  fetchBackendSession,
}));
// Next's redirect() also throws, which is what stops the page from rendering.
vi.mock("next/navigation", () => ({
  redirect: (url: string) => {
    throw new Error(`redirect:${url}`);
  },
  useRouter: () => ({ refresh: vi.fn() }),
}));

const loggedIn = (value: boolean) =>
  getSession.mockResolvedValue({ data: { session: value ? { access_token: "token" } : null } });
const backend = (status: "active" | "inactive", credits: number) =>
  fetchBackendSession.mockResolvedValue({
    status: "ok",
    data: { user: { id: "user-1", email: null }, entitlement: { user_id: "user-1", status, credits } },
  });
const backendDown = () => fetchBackendSession.mockResolvedValue({ status: "unavailable" });

const app = async () => renderToStaticMarkup(await AppPage());
const paywall = async (params: { test?: string; backend?: string; payment?: string; buy?: string } = {}) =>
  renderToStaticMarkup(await PaywallPage({ searchParams: Promise.resolve(params) }));

beforeEach(() => {
  vi.clearAllMocks();
  loggedIn(true);
});

describe("/app", () => {
  it("sends logged-out users to login", async () => {
    loggedIn(false);
    await expect(app()).rejects.toThrow("redirect:/login");
    expect(fetchBackendSession).not.toHaveBeenCalled();
  });

  it("sends users without credits to the paywall", async () => {
    backend("inactive", 0);
    await expect(app()).rejects.toThrow(/^redirect:\/paywall$/);
  });

  it("sends users to the paywall with a notice when the backend is down", async () => {
    backendDown();
    await expect(app()).rejects.toThrow("redirect:/paywall?backend=unavailable");
  });

  it("stays open when the credits run out", async () => {
    backend("active", 0);
    expect(await app()).toMatch(/Credits: (<!-- -->)?0/);
  });

  it("shows the workspace and credits to entitled users", async () => {
    backend("active", 5);
    expect(await app()).toMatch(/Credits: (<!-- -->)?5/);
    expect(fetchBackendSession).toHaveBeenCalledWith("token");
  });
});

describe("/paywall", () => {
  it("sends logged-out users to login", async () => {
    loggedIn(false);
    await expect(paywall()).rejects.toThrow("redirect:/login");
  });

  it("sends entitled users to the app", async () => {
    backend("active", 5);
    await expect(paywall()).rejects.toThrow("redirect:/app");
  });

  it("sells more credits to unlocked users who ran out", async () => {
    backend("active", 0);
    expect(await paywall()).toContain("Redeem coupon");
  });

  it("lets users with credits buy more", async () => {
    backend("active", 5);
    const html = await paywall({ buy: "credits" });
    expect(html).toContain("Card payment");
    expect(html).not.toContain("Stripe test mode is active");
  });

  it("stays open for entitled users in Stripe test mode", async () => {
    backend("active", 5);
    expect(await paywall({ test: "stripe" })).toContain("Stripe test mode is active");
  });

  it("shows the unlock options to users without credits", async () => {
    backend("inactive", 0);
    const html = await paywall();
    expect(html).toContain("Redeem coupon");
    expect(html).not.toContain("Backend is not reachable");
  });

  it("shows a notice instead of redirecting when the backend is down", async () => {
    backendDown();
    expect(await paywall()).toContain("Backend is not reachable");
  });
});

describe("/paywall after Stripe checkout", () => {
  it("shows a processing state until the webhook grants credits", async () => {
    backend("inactive", 0);
    expect(await paywall({ payment: "success" })).toContain("Confirming your payment");
  });

  it("opens the app once credits are granted", async () => {
    backend("active", 5);
    await expect(paywall({ payment: "success" })).rejects.toThrow("redirect:/app");
  });

  it("confirms a cancelled payment", async () => {
    backend("inactive", 0);
    const html = await paywall({ payment: "cancelled" });
    expect(html).toContain("Payment was cancelled");
    expect(html).not.toContain("Confirming your payment");
  });
});

it("/paywell redirects to the paywall in Stripe test mode", () => {
  expect(() => PaywellTypoPage()).toThrow("redirect:/paywall?test=stripe");
});
