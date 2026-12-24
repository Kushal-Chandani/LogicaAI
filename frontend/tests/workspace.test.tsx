// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Workspace } from "@/components/workspace";
import { ApiError, type RunEvent } from "@/lib/api";

const { api, streamRun, downloadReport } = vi.hoisted(() => ({
  api: vi.fn(),
  streamRun: vi.fn(),
  downloadReport: vi.fn(),
}));
vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  api,
  streamRun,
  downloadReport,
}));

const provider = (id: string, name: string, model: string | null) => ({
  id,
  name,
  model,
  base_url: "https://x.example/v1",
  key_hint: model ? "1234" : null,
  configured: model !== null,
});
const threads = [
  { id: "t1", title: "First chat", provider: "groq", model: "llama" },
  { id: "t2", title: "Second chat", provider: "openrouter", model: "gpt" },
];
const messages = (text: string) => [
  { id: `${text}-1`, role: "user", content: `${text} question`, sources: [], activity: [] },
  { id: `${text}-2`, role: "assistant", content: `${text} answer`, sources: [{ id: 1, title: `${text} source`, url: "https://a.example" }], activity: [] },
];

const usage = (input_tokens: number) => ({
  model_calls: input_tokens ? 1 : 0,
  cache_hits: 0,
  input_tokens,
  output_tokens: 5,
  cached_tokens: 0,
  cost_usd: 0.5,
  unpriced_calls: 0,
});

type Handler = (body?: unknown) => unknown;
let routes: Record<string, Handler>;

beforeEach(() => {
  routes = {
    "GET /providers": () => [provider("groq", "Groq", "llama"), provider("openrouter", "OpenRouter", "gpt")],
    "GET /threads": () => threads,
    "GET /threads/t1/usage": () => usage(1200),
    "GET /threads/t2/usage": () => usage(0),
    "GET /threads/t3/usage": () => usage(10),
    "GET /prices": () => [],
    "GET /billing/history": () => [],
    "GET /reports": () => [],
    "GET /api-keys": () => [],
    "GET /threads/t1": () => ({ ...threads[0], messages: messages("one") }),
    "GET /threads/t2": () => ({ ...threads[1], messages: messages("two") }),
  };
  streamRun.mockReset();
  api.mockReset();
  api.mockImplementation(async (path: string, method = "GET", body?: unknown) => {
    const handler = routes[`${method} ${path}`];
    if (!handler) {
      throw new Error(`Unexpected request: ${method} ${path}`);
    }
    return handler(body);
  });
});
afterEach(cleanup);

const done = (text: string, credits = 4) => ({ type: "done", messages: messages(text), credits }) as RunEvent;
const answers = (...events: RunEvent[]) =>
  streamRun.mockImplementation(async function* () {
    yield* events;
  });

// The open chat's title is also the page heading, so look for chats in the sidebar.
const chats = () => within(screen.getByRole("navigation", { name: "Chats" }));
const open = async (title: string) => fireEvent.click(await chats().findByText(title));
const ask = async (text: string) => {
  await chats().findByText("First chat");
  fireEvent.change(screen.getByLabelText("Message"), { target: { value: text } });
  fireEvent.click(screen.getByText("Send"));
};
const calls = (method: string, path: string) =>
  api.mock.calls.filter(([p, m]) => p === path && (m ?? "GET") === method).map(([, , body]) => body);

describe("Workspace", () => {
  it("opens a thread with its messages and model", async () => {
    render(<Workspace credits={5} />);
    await open("Second chat");

    expect(await screen.findByText("two answer")).toBeTruthy();
    expect((screen.getByLabelText("Provider") as HTMLSelectElement).value).toBe("openrouter");
    expect((screen.getByLabelText("Model") as HTMLInputElement).value).toBe("gpt");
  });

  it("creates a thread with the first message", async () => {
    const created = { id: "t3", title: "Why?", provider: "groq", model: "llama" };
    routes["POST /threads"] = () => created;
    answers(done("new"));
    render(<Workspace credits={5} />);
    await ask("Why?");

    expect(await screen.findByText("new answer")).toBeTruthy();
    expect(calls("POST", "/threads")).toEqual([{ title: "Why?", provider: "groq", model: "llama" }]);
    expect(streamRun).toHaveBeenCalledWith("t3", "Why?");
    expect(screen.getByText(/Credits: 4/)).toBeTruthy();
    expect((screen.getByLabelText("Message") as HTMLTextAreaElement).value).toBe("");
  });

  it("saves a changed model before sending", async () => {
    routes["PATCH /threads/t1"] = () => threads[0];
    answers(done("next"));
    render(<Workspace credits={5} />);
    await open("First chat");
    await screen.findByText("one answer");
    fireEvent.change(screen.getByLabelText("Provider"), { target: { value: "openrouter" } });
    await ask("More");

    expect(await screen.findByText("next answer")).toBeTruthy();
    expect(screen.getByText("one answer")).toBeTruthy();
    expect(calls("PATCH", "/threads/t1")).toEqual([{ provider: "openrouter", model: "gpt" }]);
  });

  it("shows an error and gives the message back", async () => {
    answers({ type: "error", message: "The model provider returned an error (401)", credits: 3 });
    render(<Workspace credits={5} />);
    await open("First chat");
    await ask("More");

    expect((await screen.findByRole("alert")).textContent).toContain("returned an error (401)");
    expect((screen.getByLabelText("Message") as HTMLTextAreaElement).value).toBe("More");
    expect(screen.getByText(/Credits: 3/)).toBeTruthy();
  });

  it("accepts the next question while the thread list is still reloading", async () => {
    answers(done("next"));
    render(<Workspace credits={5} />);
    await open("First chat");
    await screen.findByText("one answer");
    routes["GET /threads"] = () => new Promise(() => {});
    await ask("More");
    await screen.findByText("next answer");

    expect(screen.queryByText("Thinking...")).toBeNull();
    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "Again" } });
    expect((screen.getByText("Send") as HTMLButtonElement).disabled).toBe(false);
  });

  it("shows live progress and links the sources", async () => {
    let finish: () => void = () => {};
    streamRun.mockImplementation(async function* () {
      yield { type: "thinking", step: 1 };
      yield { type: "search", query: "moon" };
      yield { type: "results", query: "moon", count: 6 };
      await new Promise<void>((resolve) => (finish = resolve));
      yield done("live");
    });
    render(<Workspace credits={5} />);
    await open("First chat");
    await ask("More");

    expect(await screen.findByText("Searched for “moon”: 6 results")).toBeTruthy();
    finish();
    const link = (await screen.findByText("live source")) as HTMLAnchorElement;
    expect(link.href).toBe("https://a.example/");
    expect(link.rel).toContain("noopener");
    expect(screen.queryByText(/Searched for/)).toBeNull();
  });

  it("shows why a request was refused", async () => {
    streamRun.mockImplementation(async function* () {
      throw new ApiError(409, "Still working");
    });
    render(<Workspace credits={5} />);
    await open("First chat");
    await ask("More");

    expect((await screen.findByRole("alert")).textContent).toBe("Still working");
  });

  it("offers more credits instead of sending when none are left", async () => {
    render(<Workspace credits={0} />);
    await ask("More");

    expect((screen.getByText("Get more credits") as HTMLAnchorElement).getAttribute("href")).toBe(
      "/paywall?buy=credits",
    );
    expect((screen.getByText("Send") as HTMLButtonElement).disabled).toBe(true);
    expect(api).not.toHaveBeenCalledWith("/threads", "POST", expect.anything());
  });

  it("does not show an answer in the wrong chat", async () => {
    let answer: () => void = () => {};
    streamRun.mockImplementation(async function* () {
      yield { type: "thinking", step: 1 };
      await new Promise<void>((resolve) => (answer = resolve));
      yield done("late");
    });
    render(<Workspace credits={5} />);
    await open("First chat");
    await ask("More");
    expect(await screen.findByText("Thinking...")).toBeTruthy();

    await open("Second chat");
    await screen.findByText("two answer");
    expect(screen.queryByText("Thinking...")).toBeNull();
    answer();
    await waitFor(() => expect(calls("GET", "/threads")).toHaveLength(2));

    expect(screen.queryByText("late answer")).toBeNull();
  });

  it("shows usage per chat and refreshes it after an answer", async () => {
    answers(done("next"));
    render(<Workspace credits={5} />);
    await open("First chat");
    expect(await screen.findByText(/1,200 in/)).toBeTruthy();

    routes["GET /threads/t1/usage"] = () => usage(3400);
    await ask("More");
    expect(await screen.findByText(/3,400 in/)).toBeTruthy();

    await open("Second chat");
    await screen.findByText("two answer");
    expect(screen.queryByText(/3,400 in/)).toBeNull();
  });

  it("creates and downloads a report of a finished chat", async () => {
    const report = { id: "r1", thread_id: "t1", title: "First chat", created_at: "2026-12-24T12:00:00Z" };
    routes["POST /threads/t1/reports"] = () => report;
    render(<Workspace credits={5} />);
    await screen.findByText("First chat");
    expect(screen.queryByText("Create PDF report")).toBeNull();

    await open("First chat");
    fireEvent.click(await screen.findByText("Create PDF report"));
    await waitFor(() => expect(downloadReport).toHaveBeenCalledWith(report));

    fireEvent.click(screen.getByText("Reports"));
    expect(await screen.findByText(/No reports yet/)).toBeTruthy();
    expect(screen.queryByLabelText("Message")).toBeNull();
    fireEvent.click(screen.getByText("Back to chat"));
    expect(screen.getByText("one answer")).toBeTruthy();
  });

  it("renames and filters chats", async () => {
    routes["PATCH /threads/t1"] = () => threads[0];
    const prompt = vi.spyOn(window, "prompt").mockReturnValue("  ");
    render(<Workspace credits={5} />);
    fireEvent.click(await screen.findByLabelText("Rename First chat"));
    expect(calls("PATCH", "/threads/t1")).toHaveLength(0);

    prompt.mockReturnValue(" Moon ");
    fireEvent.click(screen.getByLabelText("Rename First chat"));
    expect(await screen.findByText("Moon")).toBeTruthy();
    expect(calls("PATCH", "/threads/t1")).toEqual([{ title: "Moon" }]);

    fireEvent.change(screen.getByLabelText("Filter chats"), { target: { value: "mOO" } });
    expect(screen.queryByText("Second chat")).toBeNull();
    fireEvent.change(screen.getByLabelText("Filter chats"), { target: { value: "zzz" } });
    expect(screen.getByText("No matching chats")).toBeTruthy();
  });

  it("deletes a thread after confirmation", async () => {
    routes["DELETE /threads/t1"] = () => undefined;
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(false);
    render(<Workspace credits={5} />);
    const button = await screen.findByLabelText("Delete First chat");

    fireEvent.click(button);
    expect(calls("DELETE", "/threads/t1")).toHaveLength(0);

    confirm.mockReturnValue(true);
    fireEvent.click(button);
    await waitFor(() => expect(chats().queryByText("First chat")).toBeNull());
  });

  it("guides new users to add a provider key", async () => {
    let saved = false;
    routes["GET /providers"] = () => [provider("groq", "Groq", saved ? "llama" : null)];
    routes["PUT /providers/groq"] = () => void (saved = true);
    render(<Workspace credits={5} />);
    fireEvent.click(await screen.findByText("Open settings"));

    const form = within(screen.getByRole("form", { name: "Groq" }));
    fireEvent.change(form.getByLabelText("Model"), { target: { value: "llama" } });
    fireEvent.change(form.getByLabelText("API key"), { target: { value: "gsk_1" } });
    fireEvent.click(form.getByText("Save"));

    expect(await form.findByText("Saved.")).toBeTruthy();
    expect(calls("PUT", "/providers/groq")).toEqual([{ model: "llama", api_key: "gsk_1", base_url: null }]);
    expect((form.getByLabelText("API key") as HTMLInputElement).value).toBe("");
    fireEvent.click(screen.getByText("Back to chat"));
    expect((screen.getByLabelText("Provider") as HTMLSelectElement).value).toBe("groq");
  });
});
