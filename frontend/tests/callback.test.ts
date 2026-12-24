import { beforeEach, expect, it, vi } from "vitest";
import { GET } from "@/app/auth/callback/route";

const { exchangeCodeForSession } = vi.hoisted(() => ({ exchangeCodeForSession: vi.fn() }));
vi.mock("@/lib/supabase/server", () => ({
  createClient: async () => ({ auth: { exchangeCodeForSession } }),
}));

beforeEach(() => {
  exchangeCodeForSession.mockReset();
});

it("exchanges the code and redirects to the paywall", async () => {
  const response = await GET(new Request("http://localhost:3000/auth/callback?code=abc"));

  expect(exchangeCodeForSession).toHaveBeenCalledWith("abc");
  expect(response.headers.get("location")).toBe("http://localhost:3000/paywall");
});

it("redirects without exchanging when there is no code", async () => {
  const response = await GET(new Request("http://localhost:3000/auth/callback"));

  expect(exchangeCodeForSession).not.toHaveBeenCalled();
  expect(response.headers.get("location")).toBe("http://localhost:3000/paywall");
});
