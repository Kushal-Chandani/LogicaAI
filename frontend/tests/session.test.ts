import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchBackendSession, hasCredits, isUnlocked } from "@/lib/session";

const data = {
  user: { id: "user-1", email: "a@example.com" },
  entitlement: { user_id: "user-1", credits: 5, status: "active" as const },
};

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
  vi.resetModules();
});

describe("fetchBackendSession", () => {
  it("returns the session and sends the access token", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json(data));
    vi.stubGlobal("fetch", fetchMock);

    expect(await fetchBackendSession("token")).toEqual({ status: "ok", data });
    expect(fetchMock).toHaveBeenCalledWith(
      "http://localhost:8000/auth/session",
      expect.objectContaining({ headers: { Authorization: "Bearer token" }, cache: "no-store" }),
    );
  });

  it("reports the backend as unavailable on an error response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("", { status: 500 })));
    expect(await fetchBackendSession("token")).toEqual({ status: "unavailable" });
  });

  it("reports the backend as unavailable on a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("fetch failed")));
    expect(await fetchBackendSession("token")).toEqual({ status: "unavailable" });
  });
});

describe("entitlement", () => {
  it.each([
    ["active", 5, true, true],
    ["active", 0, true, false],
    ["inactive", 5, false, false],
    ["inactive", 0, false, false],
  ] as const)("%s with %i credits: unlocked %s, has credits %s", (status, credits, unlocked, usable) => {
    const entitlement = { user_id: "user-1", status, credits };
    expect(isUnlocked(entitlement)).toBe(unlocked);
    expect(hasCredits(entitlement)).toBe(usable);
  });
});

describe("backendUrl", () => {
  it("strips a trailing slash", async () => {
    vi.stubEnv("NEXT_PUBLIC_BACKEND_URL", "https://api.example.com/");
    vi.resetModules();
    expect((await import("@/lib/env")).backendUrl).toBe("https://api.example.com");
  });
});
