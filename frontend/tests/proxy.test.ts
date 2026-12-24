import { NextRequest } from "next/server";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { proxy } from "@/proxy";

const { getUser } = vi.hoisted(() => ({ getUser: vi.fn() }));
vi.mock("@supabase/ssr", () => ({ createServerClient: () => ({ auth: { getUser } }) }));

const visit = async (path: string) => {
  const response = await proxy(new NextRequest(`http://localhost:3000${path}`));
  return response.headers.get("location");
};

describe("proxy, logged out", () => {
  beforeEach(() => getUser.mockResolvedValue({ data: { user: null } }));

  it.each(["/app", "/app/thread", "/paywall", "/paywall?test=stripe"])("redirects %s to login", async (path) => {
    expect(await visit(path)).toBe("http://localhost:3000/login");
  });

  it.each(["/", "/login", "/auth/callback?code=abc"])("allows %s", async (path) => {
    expect(await visit(path)).toBeNull();
  });
});

describe("proxy, logged in", () => {
  beforeEach(() => getUser.mockResolvedValue({ data: { user: { id: "user-1" } } }));

  it("redirects /login to the paywall", async () => {
    expect(await visit("/login")).toBe("http://localhost:3000/paywall");
  });

  it.each(["/", "/app", "/paywall"])("allows %s", async (path) => {
    expect(await visit(path)).toBeNull();
  });
});
