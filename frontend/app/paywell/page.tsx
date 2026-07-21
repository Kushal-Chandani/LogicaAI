import { redirect } from "next/navigation";

export default function PaywellTypoPage() {
  redirect("/paywall?test=stripe");
}
