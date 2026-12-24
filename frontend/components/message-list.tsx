import type { ReactNode } from "react";
import type { Message, Source } from "@/lib/api";

const linkClass = "text-pine underline";

/** Turns [1] and [1, 2] into links to their sources. Numbers without a source stay as text. */
function withCitations(message: Message): ReactNode {
  const sources = new Map<number, Source>(message.sources.map((source) => [source.id, source]));
  if (sources.size === 0) {
    return message.content;
  }
  return message.content.split(/(\[\d+(?:\s*,\s*\d+)*\])/).map((part, index) => {
    if (index % 2 === 0) {
      return part;
    }
    return part.split(/(\d+)/).map((piece, position) => {
      const source = position % 2 === 1 ? sources.get(Number(piece)) : undefined;
      return source ? (
        <a
          key={`${index}-${position}`}
          href={source.url}
          title={source.title}
          target="_blank"
          rel="noopener noreferrer"
          className={linkClass}
        >
          {piece}
        </a>
      ) : (
        piece
      );
    });
  });
}

function domain(url: string): string {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

function SearchActivity({ activity }: { activity: Message["activity"] }) {
  return (
    <details className="mb-3 text-sm text-ink/65">
      <summary className="cursor-pointer">
        {activity.length === 1 ? "Ran 1 web search" : `Ran ${activity.length} web searches`}
      </summary>
      <ul className="mt-1 grid gap-1 border-l-2 border-line pl-3">
        {activity.map(({ query, count }, index) => (
          <li key={index}>
            “{query}”: {count === null ? "failed" : `${count} results`}
          </li>
        ))}
      </ul>
    </details>
  );
}

export function MessageList({ messages }: { messages: Message[] }) {
  return (
    <ol className="mx-auto grid max-w-3xl gap-4" aria-label="Messages">
      {messages.map((message) => (
        <li
          key={message.id}
          className={
            message.role === "user"
              ? "ml-auto max-w-[85%] border border-ink bg-ink px-4 py-3 text-white"
              : "min-w-0 border border-line bg-white px-4 py-3 text-ink"
          }
        >
          {message.activity.length > 0 ? <SearchActivity activity={message.activity} /> : null}
          <p className="whitespace-pre-wrap break-words leading-7">{withCitations(message)}</p>
          {message.sources.length > 0 ? (
            <div className="mt-4 border-t border-line pt-3 text-sm">
              <h3 className="font-semibold">Sources</h3>
              <ul className="mt-1 grid gap-1">
                {message.sources.map((source) => (
                  <li key={source.id} className="truncate">
                    [{source.id}]{" "}
                    <a href={source.url} target="_blank" rel="noopener noreferrer" className={linkClass}>
                      {source.title}
                    </a>{" "}
                    <span className="text-ink/60">{domain(source.url)}</span>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </li>
      ))}
    </ol>
  );
}
