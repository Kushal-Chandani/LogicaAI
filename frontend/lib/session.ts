import { backendUrl } from "@/lib/env";

export type Entitlement = {
  user_id: string;
  credits: number;
  status: "active" | "inactive";
  updated_at?: string;
};

export type BackendSession = {
  user: { id: string; email: string | null };
  entitlement: Entitlement;
};

export type BackendSessionResult = { status: "ok"; data: BackendSession } | { status: "unavailable" };

export async function fetchBackendSession(accessToken: string): Promise<BackendSessionResult> {
  try {
    const response = await fetch(`${backendUrl}/auth/session`, {
      headers: { Authorization: `Bearer ${accessToken}` },
      cache: "no-store",
    });
    if (!response.ok) {
      return { status: "unavailable" };
    }
    return { status: "ok", data: (await response.json()) as BackendSession };
  } catch {
    return { status: "unavailable" };
  }
}

export function hasActiveEntitlement(entitlement: Entitlement): boolean {
  return entitlement.status === "active" && entitlement.credits > 0;
}
