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

export type Message = { id: string; role: "user" | "assistant"; content: string };

export type Thread = { id: string; title: string; provider: string; model: string };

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

export function errorMessage(error: unknown): string {
  return error instanceof ApiError ? error.message : "Something went wrong.";
}
