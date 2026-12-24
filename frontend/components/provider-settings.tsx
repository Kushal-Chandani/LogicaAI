"use client";

import { useState } from "react";
import { api, errorMessage, type Provider } from "@/lib/api";

export const inputClass = "mt-1 w-full border border-line px-3 py-2 text-sm outline-none focus:border-ink";

function ProviderForm({ provider, onChange }: { provider: Provider; onChange: () => Promise<void> }) {
  const [model, setModel] = useState(provider.model ?? "");
  const [apiKey, setApiKey] = useState("");
  const [baseUrl, setBaseUrl] = useState(provider.base_url ?? "");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const run = async (action: () => Promise<void>, done: string) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      setApiKey("");
      await onChange();
      setMessage(done);
    } catch (error) {
      setMessage(errorMessage(error));
    } finally {
      setBusy(false);
    }
  };

  const save = () =>
    run(
      () =>
        api(`/providers/${provider.id}`, "PUT", {
          model,
          api_key: apiKey || null,
          base_url: provider.id === "custom" ? baseUrl : null,
        }),
      "Saved.",
    );

  return (
    <form
      aria-label={provider.name}
      className="border border-line bg-white p-5"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      <h3 className="font-semibold text-ink">{provider.name}</h3>
      {provider.id === "custom" ? (
        <label className="mt-3 block text-sm text-ink/70">
          Base URL
          <input
            className={inputClass}
            value={baseUrl}
            onChange={(event) => setBaseUrl(event.target.value)}
            placeholder="https://api.example.com/v1"
            required
          />
        </label>
      ) : null}
      <label className="mt-3 block text-sm text-ink/70">
        Model
        <input
          className={inputClass}
          value={model}
          onChange={(event) => setModel(event.target.value)}
          placeholder="Model ID from the provider"
          required
        />
      </label>
      <label className="mt-3 block text-sm text-ink/70">
        API key
        <input
          className={inputClass}
          type="password"
          autoComplete="off"
          value={apiKey}
          onChange={(event) => setApiKey(event.target.value)}
          placeholder={provider.configured ? `Saved, ends in ${provider.key_hint || "****"}` : ""}
          required={!provider.configured}
        />
      </label>
      <div className="mt-4 flex items-center gap-3">
        <button disabled={busy} className="border border-pine bg-pine px-4 py-2 text-sm text-white disabled:opacity-60">
          Save
        </button>
        {provider.configured ? (
          <button
            type="button"
            disabled={busy}
            className="border border-line px-4 py-2 text-sm text-signal disabled:opacity-60"
            onClick={() => run(() => api(`/providers/${provider.id}`, "DELETE"), "Key removed.")}
          >
            Remove key
          </button>
        ) : null}
        {message ? (
          <p role="status" className="text-sm text-ink/70">
            {message}
          </p>
        ) : null}
      </div>
    </form>
  );
}

export function ProviderSettings({ providers, onChange }: { providers: Provider[]; onChange: () => Promise<void> }) {
  return (
    <section>
      <h2 className="text-xl font-semibold text-ink">Model providers</h2>
      <p className="mt-2 text-sm text-ink/65">
        Chats use your own provider account. Keys are encrypted and never shown again after saving.
      </p>
      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        {providers.map((provider) => (
          <ProviderForm key={provider.id} provider={provider} onChange={onChange} />
        ))}
      </div>
    </section>
  );
}
