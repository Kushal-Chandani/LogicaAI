import type { RunEvent } from "@/lib/api";

/** Folds the events of a run into one line per search. */
function steps(events: RunEvent[]): string[] {
  const lines: string[] = [];
  for (const event of events) {
    if (event.type === "search") {
      lines.push(`Searching for “${event.query}”...`);
    } else if (event.type === "results") {
      lines[lines.length - 1] = `Searched for “${event.query}”: ${event.count} results`;
    } else if (event.type === "search_failed") {
      lines[lines.length - 1] = `Search for “${event.query}” failed`;
    }
  }
  return lines;
}

export function RunProgress({ events }: { events: RunEvent[] }) {
  return (
    <div role="status" className="grid gap-1 border-l-2 border-pine pl-4 text-sm text-ink/65">
      {steps(events).map((line, index) => (
        <p key={index}>{line}</p>
      ))}
      {events.at(-1)?.type === "search" ? null : <p>Thinking...</p>}
    </div>
  );
}
