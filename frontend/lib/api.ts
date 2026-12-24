import { backendUrl } from "@/lib/env";
import { createClient } from "@/lib/supabase/client";

export type Provider = {
  id: string;
  name: string;
  base_url: string | null;
  model: string | null;
  key_hint: string | null;
  configured: boolean;
};

export type Source = { id: number; title: string; url: string };

export type Message = {
  id: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  /** Web searches behind an answer. The count is null when a search failed. */
  activity: { query: string; count: number | null }[];
};

export type Thread = { id: string; title: string; provider: string; model: string };

export type Usage = {
  model_calls: number;
  cache_hits: number;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  cost_usd: number;
  unpriced_calls: number;
};

/** US dollars per million tokens. */
export type Price = {
  provider: string;
  model: string;
  input_price: number;
  output_price: number;
  cached_price: number | null;
};

export type ApiKey = { id: string; name: string; key_hint: string };

export type Report = { id: string; thread_id: string | null; title: string; created_at: string };

export type CreditChange = { id: string; delta: number; reason: string; created_at: string };

export type RunEvent =
  | { type: "thinking"; step: number }
  | { type: "search"; query: string }
  | { type: "results"; query: string; count: number }
  | { type: "search_failed"; query: string }
  | { type: "done"; messages: Message[]; credits: number }
  | { type: "error"; message: string; credits: number };

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Calls the backend with the current session, and turns every failure into an ApiError with a readable message. */
export async function request(path: string, method = "GET", body?: unknown): Promise<Response> {
  const { data } = await createClient().auth.getSession();
  if (!data.session) {
    throw new ApiError(401, "Your session has expired. Please sign in again.");
  }

  let response: Response;
  try {
    response = await fetch(`${backendUrl}${path}`, {
      method,
      headers: {
        Authorization: `Bearer ${data.session.access_token}`,
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, "Could not reach the backend.");
  }

  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    throw new ApiError(
      response.status,
      typeof detail === "string" ? detail : (detail?.[0]?.msg ?? "Something went wrong."),
    );
  }
  return response;
}

export async function api<T = void>(path: string, method?: string, body?: unknown): Promise<T> {
  const response = await request(path, method, body);
  return (response.status === 204 ? undefined : await response.json()) as T;
}

/** Asks a question and yields the agent's progress. The last event is always "done" or "error". */
export async function* streamRun(threadId: string, content: string): AsyncGenerator<RunEvent> {
  const response = await request(`/threads/${threadId}/messages`, "POST", { content });
  const reader = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done) {
        break;
      }
      buffer += value;
      const blocks = buffer.split("\n\n");
      buffer = blocks.pop()!;
      for (const block of blocks) {
        // Other blocks are keep-alive comments.
        if (block.startsWith("data: ")) {
          const event = JSON.parse(block.slice(6)) as RunEvent;
          yield event;
          if (event.type === "done" || event.type === "error") {
            return;
          }
        }
      }
    }
  } catch {
    // Handled below, like a stream that ends early.
  } finally {
    reader.releaseLock();
  }
  throw new ApiError(0, "The connection was lost. The answer will appear in this chat when it is ready.");
}

export function reportFileName(title: string): string {
  // Keeps letters of every language and drops characters that file systems reject.
  const name = title.replace(/[^\p{L}\p{M}\p{N}_-]+/gu, " ").trim().slice(0, 80).trim();
  return `${name || "report"}.pdf`;
}

/** The PDF needs the session token, so it cannot be a plain link. */
export async function downloadReport(report: Report): Promise<void> {
  const response = await request(`/reports/${report.id}/pdf`);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = reportFileName(report.title);
  link.click();
  // Revoking right away can cancel the download in some browsers.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}
