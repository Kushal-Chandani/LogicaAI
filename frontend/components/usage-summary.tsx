import type { Usage } from "@/lib/api";

const count = (value: number) => value.toLocaleString("en-US");

function cost({ cost_usd, unpriced_calls, model_calls }: Usage): string {
  // Costs per chat are often fractions of a cent.
  const amount = `$${cost_usd.toFixed(cost_usd > 0 && cost_usd < 0.01 ? 6 : 2)}`;
  if (unpriced_calls === 0) {
    return amount;
  }
  return unpriced_calls >= model_calls
    ? "unknown, add a model price in settings"
    : `${amount}, not counting calls without a price (${count(unpriced_calls)})`;
}

export function UsageSummary({ usage }: { usage: Usage }) {
  if (usage.model_calls + usage.cache_hits === 0) {
    return null;
  }
  return (
    <p aria-label="Usage of this chat" className="mt-1 text-sm text-ink/60">
      Tokens: {count(usage.input_tokens)} in
      {usage.cached_tokens > 0 ? ` (${count(usage.cached_tokens)} cached)` : ""}, {count(usage.output_tokens)} out ·
      Cost: {cost(usage)}
      {usage.cache_hits > 0 ? ` · ${count(usage.cache_hits)} from cache` : ""}
    </p>
  );
}
