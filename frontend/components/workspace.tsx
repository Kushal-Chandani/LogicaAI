"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { ApiKeySettings } from "@/components/api-key-settings";
import { BillingStatus } from "@/components/billing-status";
import { MessageList } from "@/components/message-list";
import { PriceSettings } from "@/components/price-settings";
import { ProviderSettings } from "@/components/provider-settings";
import { ReportList } from "@/components/report-list";
import { RunProgress } from "@/components/run-progress";
import { UsageSummary } from "@/components/usage-summary";
import {
  api,
  ApiError,
  downloadReport,
  errorMessage,
  streamRun,
  type Message,
  type Provider,
  type Report,
  type RunEvent,
  type Thread,
  type Usage,
} from "@/lib/api";

export function Workspace({ credits: initialCredits }: { credits: number }) {
  const [credits, setCredits] = useState(initialCredits);
  const [threads, setThreads] = useState<Thread[]>([]);
  const [providers, setProviders] = useState<Provider[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [providerId, setProviderId] = useState("");
  const [model, setModel] = useState("");
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState<{ threadId: string | null; content: string } | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [progress, setProgress] = useState<RunEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<"chat" | "settings" | "reports">("chat");
  const [filter, setFilter] = useState("");
  const [creatingReport, setCreatingReport] = useState(false);
  const [loaded, setLoaded] = useState(false);
  // Lets slow responses check whether the user has moved to another chat.
  const activeRef = useRef<string | null>(null);

  const configured = providers.filter((provider) => provider.configured);

  const loadProviders = async () => setProviders(await api<Provider[]>("/providers"));
  const loadThreads = async () => setThreads(await api<Thread[]>("/threads"));

  // Usage is extra information, so the chat works without it.
  const loadUsage = async (threadId: string) => {
    const loadedUsage = await api<Usage>(`/threads/${threadId}/usage`).catch(() => null);
    if (activeRef.current === threadId) {
      setUsage(loadedUsage);
    }
  };

  useEffect(() => {
    Promise.all([api<Provider[]>("/providers"), api<Thread[]>("/threads")])
      .then(([savedProviders, savedThreads]) => {
        setProviders(savedProviders);
        setThreads(savedThreads);
        setLoaded(true);
      })
      .catch((cause) => setError(errorMessage(cause)));
  }, []);

  // Without a choice, fall back to the first provider that has a key.
  const selected = providerId ? providers.find((provider) => provider.id === providerId) : configured[0];
  const selectedModel = model || selected?.model || "";

  const activate = (id: string | null) => {
    activeRef.current = id;
    setActiveId(id);
    setMessages([]);
    setUsage(null);
    setError(null);
    setView("chat");
  };

  const newChat = () => {
    activate(null);
    setProviderId("");
    setModel("");
  };

  const openThread = async (thread: Thread) => {
    activate(thread.id);
    setProviderId(thread.provider);
    setModel(thread.model);
    void loadUsage(thread.id);
    try {
      const { messages: stored } = await api<{ messages: Message[] }>(`/threads/${thread.id}`);
      if (activeRef.current === thread.id) {
        setMessages(stored);
      }
    } catch (cause) {
      if (activeRef.current === thread.id) {
        setError(errorMessage(cause));
      }
    }
  };

  const deleteThread = async (thread: Thread) => {
    if (!window.confirm(`Delete "${thread.title}"?`)) {
      return;
    }
    try {
      await api(`/threads/${thread.id}`, "DELETE");
      setThreads((current) => current.filter((item) => item.id !== thread.id));
      if (activeRef.current === thread.id) {
        newChat();
      }
    } catch (cause) {
      setError(errorMessage(cause));
    }
  };

  const renameThread = async (thread: Thread) => {
    const title = window.prompt("Chat name", thread.title)?.trim().slice(0, 200);
    if (!title || title === thread.title) {
      return;
    }
    try {
      await api(`/threads/${thread.id}`, "PATCH", { title });
      setThreads((current) => current.map((item) => (item.id === thread.id ? { ...item, title } : item)));
    } catch (cause) {
      setError(errorMessage(cause));
    }
  };

  const createReport = async (threadId: string) => {
    setCreatingReport(true);
    setError(null);
    try {
      await downloadReport(await api<Report>(`/threads/${threadId}/reports`, "POST"));
    } catch (cause) {
      setError(errorMessage(cause));
    } finally {
      setCreatingReport(false);
    }
  };

  const send = async () => {
    const content = draft.trim();
    if (!content || !selected || !selectedModel || pending || credits === 0) {
      return;
    }
    let threadId = activeId;
    setPending({ threadId, content });
    setProgress([]);
    setDraft("");
    setError(null);
    try {
      const choice = { provider: selected.id, model: selectedModel };
      const current = threads.find((thread) => thread.id === threadId);
      if (!threadId) {
        const created = await api<Thread>("/threads", "POST", { title: content, ...choice });
        setThreads((items) => [created, ...items]);
        if (activeRef.current === null) {
          activeRef.current = created.id;
          setActiveId(created.id);
          setProviderId(created.provider);
          setModel(created.model);
        }
        threadId = created.id;
        setPending({ threadId, content });
      } else if (current?.provider !== choice.provider || current?.model !== choice.model) {
        await api(`/threads/${threadId}`, "PATCH", choice);
      }
      for await (const event of streamRun(threadId, content)) {
        if (event.type === "done") {
          setCredits(event.credits);
          setPending(null);
          if (activeRef.current === threadId) {
            setMessages((items) => [...items, ...event.messages]);
          }
        } else if (event.type === "error") {
          setCredits(event.credits);
          throw new ApiError(502, event.message);
        } else {
          setProgress((events) => [...events, event]);
        }
      }
      // Only reorders the sidebar, so it must not hold up or fail the answer.
      loadThreads().catch(() => {});
    } catch (cause) {
      if (activeRef.current === threadId) {
        setError(errorMessage(cause));
        setDraft((text) => text || content);
      }
    } finally {
      setPending(null);
      if (threadId) {
        void loadUsage(threadId);
      }
    }
  };

  const showPending = pending !== null && pending.threadId === activeId;
  const visibleThreads = threads.filter((thread) => thread.title.toLowerCase().includes(filter.trim().toLowerCase()));
  const activeTitle = threads.find((thread) => thread.id === activeId)?.title;

  return (
    <main className="grid min-h-screen bg-paper lg:h-screen lg:grid-cols-[280px_1fr]">
      <aside className="flex flex-col border-b border-line bg-white p-6 lg:min-h-0 lg:border-b-0 lg:border-r">
        <p className="text-sm font-semibold uppercase tracking-[0.18em] text-signal">LogicaAI</p>
        <button
          onClick={newChat}
          className="mt-6 w-full border border-ink bg-ink px-4 py-3 text-left text-sm font-medium text-white"
        >
          New chat
        </button>
        {threads.length > 0 ? (
          <input
            type="search"
            aria-label="Filter chats"
            placeholder="Filter chats"
            value={filter}
            onChange={(event) => setFilter(event.target.value)}
            className="mt-6 w-full border border-line px-3 py-2 text-sm outline-none focus:border-ink"
          />
        ) : null}
        <nav aria-label="Chats" className="mt-3 max-h-60 flex-1 overflow-y-auto lg:max-h-none">
          {threads.length > 0 && visibleThreads.length === 0 ? (
            <p className="px-3 py-2 text-sm text-ink/60">No matching chats</p>
          ) : null}
          <ul className="grid gap-1">
            {visibleThreads.map((thread) => (
              <li key={thread.id} className={`flex ${thread.id === activeId ? "bg-paper" : ""}`}>
                <button
                  onClick={() => openThread(thread)}
                  aria-current={thread.id === activeId ? "true" : undefined}
                  className="min-w-0 flex-1 truncate px-3 py-2 text-left text-sm text-ink"
                >
                  {thread.title}
                </button>
                <button
                  onClick={() => renameThread(thread)}
                  aria-label={`Rename ${thread.title}`}
                  className="px-1 text-ink/50 hover:text-ink"
                >
                  <svg aria-hidden="true" viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor">
                    <path d="M3 13l1-3.5L11 2.5l2.5 2.5-7 7L3 13z" />
                  </svg>
                </button>
                <button
                  onClick={() => deleteThread(thread)}
                  aria-label={`Delete ${thread.title}`}
                  className="px-2 text-ink/50 hover:text-signal"
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        </nav>
        <div className="mt-4 grid gap-2">
          {(["reports", "settings"] as const).map((name) => (
            <button
              key={name}
              onClick={() => setView(view === name ? "chat" : name)}
              className="border border-line px-4 py-2 text-left text-sm text-ink"
            >
              {view === name ? "Back to chat" : name === "reports" ? "Reports" : "Settings"}
            </button>
          ))}
        </div>
      </aside>

      <section className="flex min-h-0 min-w-0 flex-col p-6">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
          <div className="min-w-0">
            <h1 className="truncate text-2xl font-semibold text-ink">
              {(view === "chat" && activeTitle) || "Research workspace"}
            </h1>
            {usage && view === "chat" ? <UsageSummary usage={usage} /> : null}
          </div>
          <div className="flex items-center gap-4 text-sm text-ink/60">
            {view === "chat" && activeId && messages.length > 0 ? (
              <button
                disabled={creatingReport}
                onClick={() => createReport(activeId)}
                className="border border-line bg-white px-3 py-2 text-ink disabled:opacity-60"
              >
                {creatingReport ? "Creating report..." : "Create PDF report"}
              </button>
            ) : null}
            <p>
              Credits: {credits}
              {credits <= 1 ? (
                <Link href="/paywall?buy=credits" className="ml-3 text-signal underline">
                  Get more credits
                </Link>
              ) : null}
            </p>
          </div>
        </header>

        <div className="flex-1 overflow-y-auto py-6">
          {view === "reports" ? (
            <ReportList />
          ) : view === "settings" ? (
            <div className="grid gap-10">
              <BillingStatus credits={credits} />
              <ProviderSettings providers={providers} onChange={loadProviders} />
              <PriceSettings providers={providers} />
              <ApiKeySettings />
            </div>
          ) : (
            <>
              <MessageList messages={messages} />
              {showPending ? (
                <div className="mx-auto mt-4 grid max-w-3xl gap-4">
                  <p className="ml-auto max-w-[85%] whitespace-pre-wrap break-words border border-ink bg-ink px-4 py-3 leading-7 text-white">
                    {pending.content}
                  </p>
                  <RunProgress events={progress} />
                </div>
              ) : null}
              {activeId === null && !pending ? (
                <div className="mx-auto mt-16 max-w-xl text-center">
                  <h2 className="text-3xl font-semibold text-ink">What do you want to research?</h2>
                  {loaded && configured.length === 0 ? (
                    <p className="mt-3 leading-7 text-ink/65">
                      First add an API key for a model provider.{" "}
                      <button className="underline" onClick={() => setView("settings")}>
                        Open settings
                      </button>
                    </p>
                  ) : (
                    <p className="mt-3 leading-7 text-ink/65">Each question costs one credit.</p>
                  )}
                </div>
              ) : null}
            </>
          )}
        </div>

        {error ? (
          <p role="alert" className="mx-auto mb-3 w-full max-w-3xl border border-signal px-4 py-3 text-sm text-signal">
            {error}
          </p>
        ) : null}

        {view !== "chat" ? null : (
          <form
            className="mx-auto w-full max-w-3xl border border-line bg-white p-3"
            onSubmit={(event) => {
              event.preventDefault();
              void send();
            }}
          >
            <textarea
              aria-label="Message"
              rows={3}
              maxLength={20000}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                  event.preventDefault();
                  void send();
                }
              }}
              placeholder="Ask a question"
              className="w-full resize-none p-2 outline-none"
            />
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Provider"
                value={selected?.id ?? ""}
                onChange={(event) => {
                  setProviderId(event.target.value);
                  setModel("");
                }}
                className="border border-line bg-white px-2 py-2 text-sm"
              >
                {selected ? null : <option value="">No provider</option>}
                {providers
                  .filter((provider) => provider.configured || provider.id === selected?.id)
                  .map((provider) => (
                    <option key={provider.id} value={provider.id}>
                      {provider.name}
                    </option>
                  ))}
              </select>
              <input
                aria-label="Model"
                value={selectedModel}
                onChange={(event) => setModel(event.target.value)}
                className="min-w-0 flex-1 border border-line px-2 py-2 text-sm"
              />
              <button
                disabled={!draft.trim() || !selected || !selectedModel || pending !== null || credits === 0}
                className="border border-pine bg-pine px-5 py-2 text-sm font-medium text-white disabled:opacity-60"
              >
                Send
              </button>
            </div>
          </form>
        )}
      </section>
    </main>
  );
}
