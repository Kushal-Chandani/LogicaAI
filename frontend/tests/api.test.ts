import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { api, ApiError, errorMessage, streamRun, type RunEvent } from "@/lib/api";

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

const stream = (...chunks: string[]) =>
  new Response(
    new ReadableStream({
      start(controller) {
        chunks.forEach((chunk) => controller.enqueue(new TextEncoder().encode(chunk)));
        controller.close();
      },
    }),
  );
const collect = async (events: RunEvent[]) => {
  for await (const event of streamRun("t1", "Hi")) {
    events.push(event);
  }
};

it("reads run events that are split across chunks", async () => {
  fetchMock.mockResolvedValue(
    stream('data: {"type":"thin', 'king","step":1}\n', '\n: ping\n\ndata: {"type":"error","message":"x","credits":1}\n\n'),
  );
  const events: RunEvent[] = [];
  await collect(events);

  expect(events).toEqual([
    { type: "thinking", step: 1 },
    { type: "error", message: "x", credits: 1 },
  ]);
});

it("explains a run that is cut off", async () => {
  fetchMock.mockResolvedValue(stream('data: {"type":"thinking","step":1}\n\n'));
  const events: RunEvent[] = [];

  await expect(collect(events)).rejects.toThrow("The connection was lost");
  expect(events).toHaveLength(1);
});
