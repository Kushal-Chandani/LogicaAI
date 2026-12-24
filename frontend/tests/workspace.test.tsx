// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Workspace } from "@/components/workspace";
import { ApiError } from "@/lib/api";

const { api } = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api")>()), api }));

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
  { id: `${text}-1`, role: "user", content: `${text} question` },
  { id: `${text}-2`, role: "assistant", content: `${text} answer` },
];

type Handler = (body?: unknown) => unknown;
let routes: Record<string, Handler>;

beforeEach(() => {
  routes = {
    "GET /providers": () => [provider("groq", "Groq", "llama"), provider("openrouter", "OpenRouter", "gpt")],
    "GET /threads": () => threads,
    "GET /threads/t1": () => ({ ...threads[0], messages: messages("one") }),
    "GET /threads/t2": () => ({ ...threads[1], messages: messages("two") }),
  };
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

const open = async (title: string) => fireEvent.click(await screen.findByText(title));
const ask = async (text: string) => {
  await screen.findByText("First chat");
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
    routes["POST /threads/t3/messages"] = () => messages("new");
    render(<Workspace credits={5} />);
    await ask("Why?");

    expect(await screen.findByText("new answer")).toBeTruthy();
    expect(calls("POST", "/threads")).toEqual([{ title: "Why?", provider: "groq", model: "llama" }]);
    expect(calls("POST", "/threads/t3/messages")).toEqual([{ content: "Why?" }]);
    expect((screen.getByLabelText("Message") as HTMLTextAreaElement).value).toBe("");
  });

  it("saves a changed model before sending", async () => {
    routes["PATCH /threads/t1"] = () => threads[0];
    routes["POST /threads/t1/messages"] = () => messages("next");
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
    routes["POST /threads/t1/messages"] = () => {
      throw new ApiError(502, "The model provider returned an error (401)");
    };
    render(<Workspace credits={5} />);
    await open("First chat");
    await ask("More");

    expect((await screen.findByRole("alert")).textContent).toContain("returned an error (401)");
    expect((screen.getByLabelText("Message") as HTMLTextAreaElement).value).toBe("More");
  });

  it("does not show an answer in the wrong chat", async () => {
    let answer: (value: unknown) => void = () => {};
    routes["POST /threads/t1/messages"] = () => new Promise((resolve) => (answer = resolve));
    render(<Workspace credits={5} />);
    await open("First chat");
    await ask("More");
    expect(await screen.findByText("Thinking...")).toBeTruthy();

    await open("Second chat");
    await screen.findByText("two answer");
    expect(screen.queryByText("Thinking...")).toBeNull();
    answer(messages("late"));
    await waitFor(() => expect(calls("GET", "/threads")).toHaveLength(2));

    expect(screen.queryByText("late answer")).toBeNull();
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
    await waitFor(() => expect(screen.queryByText("First chat")).toBeNull());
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
