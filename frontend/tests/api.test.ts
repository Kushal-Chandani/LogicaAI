import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError, errorMessage } from "@/lib/api";

const { getSession } = vi.hoisted(() => ({ getSession: vi.fn() }));
vi.mock("@/lib/supabase/client", () => ({ createClient: () => ({ auth: { getSession } }) }));
const fetchMock = vi.fn();

beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  getSession.mockResolvedValue({ data: { session: { access_token: "token" } } });
});
afterEach(() => vi.unstubAllGlobals());

it("sends the session token and JSON body", async () => {
  fetchMock.mockResolvedValue(Response.json({ id: "t1" }));

  expect(await api("/threads", "POST", { title: "x" })).toEqual({ id: "t1" });
  expect(fetchMock).toHaveBeenCalledWith("http://localhost:8000/threads", {
    method: "POST",
    headers: { Authorization: "Bearer token", "Content-Type": "application/json" },
    body: '{"title":"x"}',
  });
});

it("handles empty responses", async () => {
  fetchMock.mockResolvedValue(new Response(null, { status: 204 }));
  expect(await api("/threads/t1", "DELETE")).toBeUndefined();
});

it.each([
  ["a message", Response.json({ detail: "No credits" }, { status: 402 }), "No credits"],
  ["a validation error", Response.json({ detail: [{ msg: "Too long" }] }, { status: 422 }), "Too long"],
  ["a non-JSON body", new Response("<html>", { status: 500 }), "Something went wrong."],
])("turns %s into a readable error", async (_name, response, message) => {
  fetchMock.mockResolvedValue(response);
  await expect(api("/threads")).rejects.toMatchObject({ status: response.status, message });
});

it("reports an unreachable backend and an expired session", async () => {
  fetchMock.mockRejectedValue(new TypeError("fetch failed"));
  await expect(api("/threads")).rejects.toThrow("Could not reach the backend.");

  getSession.mockResolvedValue({ data: { session: null } });
  await expect(api("/threads")).rejects.toThrow("sign in again");
});

it("hides unexpected errors from the user", () => {
  expect(errorMessage(new ApiError(400, "Shown"))).toBe("Shown");
  expect(errorMessage(new Error("internal"))).toBe("Something went wrong.");
});
