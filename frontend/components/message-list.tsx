import type { Message } from "@/lib/api";

export function MessageList({ messages }: { messages: Message[] }) {
  return (
    <ol className="mx-auto grid max-w-3xl gap-4" aria-label="Messages">
      {messages.map((message) => (
        <li
          key={message.id}
          className={
            message.role === "user"
              ? "ml-auto max-w-[85%] border border-ink bg-ink px-4 py-3 text-white"
              : "border border-line bg-white px-4 py-3 text-ink"
          }
        >
          <p className="whitespace-pre-wrap break-words leading-7">{message.content}</p>
          {message.sources.length > 0 ? (
            <div className="mt-4 border-t border-line pt-3 text-sm">
              <h3 className="font-semibold">Sources</h3>
              <ul className="mt-1 grid gap-1">
                {message.sources.map((source) => (
                  <li key={source.id} className="truncate">
                    [{source.id}]{" "}
                    <a href={source.url} target="_blank" rel="noopener noreferrer" className="text-pine underline">
                      {source.title}
                    </a>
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
