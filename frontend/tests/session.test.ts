import { afterEach, describe, expect, it, vi } from "vitest";
import { fetchBackendSession, hasActiveEntitlement } from "@/lib/session";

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

describe("hasActiveEntitlement", () => {
  it.each([
    ["active", 5, true],
    ["active", 0, false],
    ["inactive", 5, false],
    ["inactive", 0, false],
  ] as const)("%s with %i credits is %s", (status, credits, expected) => {
    expect(hasActiveEntitlement({ user_id: "user-1", status, credits })).toBe(expected);
  });
});

describe("backendUrl", () => {
  it("strips a trailing slash", async () => {
    vi.stubEnv("NEXT_PUBLIC_BACKEND_URL", "https://api.example.com/");
    vi.resetModules();
    expect((await import("@/lib/env")).backendUrl).toBe("https://api.example.com");
  });
});
