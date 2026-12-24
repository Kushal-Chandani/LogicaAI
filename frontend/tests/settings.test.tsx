// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ApiKeySettings } from "@/components/api-key-settings";
import { PriceSettings } from "@/components/price-settings";
import { UsageSummary } from "@/components/usage-summary";
import { ApiError } from "@/lib/api";

const { api } = vi.hoisted(() => ({ api: vi.fn() }));
vi.mock("@/lib/api", async (importOriginal) => ({ ...(await importOriginal<typeof import("@/lib/api")>()), api }));

beforeEach(() => {
  api.mockReset();
});
afterEach(cleanup);

const type = (label: string, value: string) =>
  fireEvent.change(screen.getByLabelText(label), { target: { value } });

describe("UsageSummary", () => {
  const usage = {
    model_calls: 2,
    cache_hits: 0,
    input_tokens: 1200,
    output_tokens: 300,
    cached_tokens: 0,
    cost_usd: 0,
    unpriced_calls: 0,
  };

  it.each([
    [{ cost_usd: 1.234 }, "Tokens: 1,200 in, 300 out · Cost: $1.23"],
    [{ cost_usd: 0.000123 }, "Tokens: 1,200 in, 300 out · Cost: $0.000123"],
    [{ unpriced_calls: 2 }, "Tokens: 1,200 in, 300 out · Cost: unknown, add a model price in settings"],
    [
      { cost_usd: 1, unpriced_calls: 1 },
      "Tokens: 1,200 in, 300 out · Cost: $1.00, not counting calls without a price (1)",
    ],
    [{ cached_tokens: 400, cache_hits: 1 }, "Tokens: 1,200 in (400 cached), 300 out · Cost: $0.00 · 1 from cache"],
  ])("%j", (changes, text) => {
    render(<UsageSummary usage={{ ...usage, ...changes }} />);
    expect(screen.getByLabelText("Usage of this chat").textContent).toBe(text);
  });

  it("is hidden for an unused chat", () => {
    const { container } = render(<UsageSummary usage={{ ...usage, model_calls: 0 }} />);
    expect(container.textContent).toBe("");
  });
});

it("saves and removes model prices", async () => {
  const price = { provider: "groq", model: "a/b&c", input_price: 1, output_price: 2, cached_price: null };
  let prices: unknown[] = [];
  api.mockImplementation(async (path: string, method?: string) => {
    if (method === "PUT") prices = [price];
    if (method === "DELETE") prices = [];
    return method ? undefined : prices;
  });
  const provider = { id: "groq", name: "Groq", base_url: null, model: null, key_hint: null, configured: false };
  render(<PriceSettings providers={[provider]} />);
  type("Model", "a/b&c");
  type("Input", "1");
  type("Output", "2");
  fireEvent.click(screen.getByText("Save price"));

  expect(await screen.findByText("groq/a/b&c")).toBeTruthy();
  expect(api).toHaveBeenCalledWith("/prices", "PUT", {
    provider: "groq",
    model: "a/b&c",
    input_price: "1",
    output_price: "2",
    cached_price: null,
  });

  fireEvent.click(screen.getByLabelText("Remove price of a/b&c"));
  await waitFor(() => expect(screen.queryByText("groq/a/b&c")).toBeNull());
  expect(api).toHaveBeenCalledWith("/prices?provider=groq&model=a%2Fb%26c", "DELETE");
});

it("shows a new API key once and deletes keys", async () => {
  api.mockResolvedValueOnce([]);
  render(<ApiKeySettings />);
  type("Key name", "Laptop");
  api.mockResolvedValueOnce({ id: "k1", name: "Laptop", key_hint: "wxyz", key: "lgai_secret_wxyz" });
  fireEvent.click(screen.getByText("Create key"));
  expect(await screen.findByText("lgai_secret_wxyz")).toBeTruthy();

  vi.spyOn(window, "confirm").mockReturnValue(true);
  api.mockResolvedValueOnce(undefined);
  fireEvent.click(screen.getByLabelText("Delete key Laptop"));
  await waitFor(() => expect(screen.queryByText("lgai_secret_wxyz")).toBeNull());
  expect(screen.queryByText("Laptop")).toBeNull();
});

it("shows API key errors", async () => {
  api.mockRejectedValue(new ApiError(0, "Could not reach the backend."));
  render(<ApiKeySettings />);
  expect((await screen.findByRole("alert")).textContent).toBe("Could not reach the backend.");
});
