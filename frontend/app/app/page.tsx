import { redirect } from "next/navigation";
import { Workspace } from "@/components/workspace";
import { fetchBackendSession, hasActiveEntitlement } from "@/lib/session";
import { createClient } from "@/lib/supabase/server";

export default async function AppPage() {
  const supabase = await createClient();
  const {
    data: { session },
  } = await supabase.auth.getSession();

  if (!session) {
    redirect("/login");
  }

  const backendSession = await fetchBackendSession(session.access_token);
  if (backendSession.status !== "ok") {
    redirect("/paywall?backend=unavailable");
  }

  if (!hasActiveEntitlement(backendSession.data.entitlement)) {
    redirect("/paywall");
  }

  return <Workspace credits={backendSession.data.entitlement.credits} />;
}
