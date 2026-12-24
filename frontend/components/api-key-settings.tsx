"use client";

import { useEffect, useState } from "react";
import { inputClass } from "@/components/provider-settings";
import { api, errorMessage, type ApiKey } from "@/lib/api";
import { backendUrl } from "@/lib/env";

export function ApiKeySettings() {
  const [keys, setKeys] = useState<ApiKey[]>([]);
  const [name, setName] = useState("");
  const [created, setCreated] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<ApiKey[]>("/api-keys")
      .then(setKeys)
      .catch((cause) => setError(errorMessage(cause)));
  }, []);

  const create = async () => {
    setError(null);
    try {
      const { key, ...row } = await api<ApiKey & { key: string }>("/api-keys", "POST", { name });
      setKeys((items) => [row, ...items]);
      setCreated(key);
      setName("");
    } catch (cause) {
      setError(errorMessage(cause));
    }
  };

  const remove = async (key: ApiKey) => {
    if (!window.confirm(`Delete "${key.name}"? Apps using it stop working.`)) {
      return;
    }
    setError(null);
    try {
      await api(`/api-keys/${key.id}`, "DELETE");
      setKeys((items) => items.filter((item) => item.id !== key.id));
      setCreated(null);
    } catch (cause) {
      setError(errorMessage(cause));
    }
  };

  return (
    <section>
      <h2 className="text-xl font-semibold text-ink">LogicaAI API keys</h2>
      <p className="mt-2 text-sm text-ink/65">
        Use your providers from any OpenAI-compatible app. Base URL: <code>{backendUrl}/v1</code>. Write models as{" "}
        <code>provider/model</code>, for example <code>groq/your-model</code>. Each request costs one credit; repeated
        requests are answered from the cache for free.
      </p>
      <form
        aria-label="Create API key"
        className="mt-4 flex items-end gap-3"
        onSubmit={(event) => {
          event.preventDefault();
          void create();
        }}
      >
        <label className="flex-1 text-sm text-ink/70">
          Key name
          <input
            className={inputClass}
            value={name}
            maxLength={100}
            onChange={(event) => setName(event.target.value)}
            required
          />
        </label>
        <button className="border border-pine bg-pine px-4 py-2 text-sm text-white">Create key</button>
      </form>
      {created ? (
        <p role="status" className="mt-3 border border-pine bg-white px-4 py-3 text-sm">
          Copy this key now. It is not shown again.
          <code className="mt-1 block break-all font-semibold">{created}</code>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="mt-3 text-sm text-signal">
          {error}
        </p>
      ) : null}
      <ul className="mt-4 grid gap-2">
        {keys.map((key) => (
          <li key={key.id} className="flex justify-between gap-2 border border-line bg-white px-4 py-2 text-sm">
            <span>
              {key.name} <span className="text-ink/60">ends in {key.key_hint}</span>
            </span>
            <button className="text-signal" aria-label={`Delete key ${key.name}`} onClick={() => remove(key)}>
              Delete
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
