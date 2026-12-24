"use client";

import { useEffect, useState } from "react";
import { inputClass } from "@/components/provider-settings";
import { api, errorMessage, type Price, type Provider } from "@/lib/api";

const FIELDS = [
  ["input_price", "Input", true],
  ["output_price", "Output", true],
  ["cached_price", "Cached input", false],
] as const;

export function PriceSettings({ providers }: { providers: Provider[] }) {
  const [prices, setPrices] = useState<Price[]>([]);
  const [message, setMessage] = useState<string | null>(null);

  useEffect(() => {
    api<Price[]>("/prices")
      .then(setPrices)
      .catch((error) => setMessage(errorMessage(error)));
  }, []);

  const run = async (action: () => Promise<void>, done: string) => {
    setMessage(null);
    try {
      await action();
      setPrices(await api<Price[]>("/prices"));
      setMessage(done);
    } catch (error) {
      setMessage(errorMessage(error));
    }
  };

  const save = (form: HTMLFormElement) => {
    const data = new FormData(form);
    const body = { ...Object.fromEntries(data), cached_price: data.get("cached_price") || null };
    return run(async () => {
      await api("/prices", "PUT", body);
      form.reset();
    }, "Price saved. It applies to new calls.");
  };

  const remove = (price: Price) => {
    const query = new URLSearchParams({ provider: price.provider, model: price.model });
    return run(() => api(`/prices?${query}`, "DELETE"), "Price removed.");
  };

  return (
    <section>
      <h2 className="text-xl font-semibold text-ink">Model prices</h2>
      <p className="mt-2 text-sm text-ink/65">
        US dollars per million tokens, from your provider&apos;s price list. OpenRouter reports its costs itself.
      </p>
      {prices.length > 0 ? (
        <ul className="mt-4 grid gap-2">
          {prices.map((price) => (
            <li
              key={`${price.provider}/${price.model}`}
              className="flex flex-wrap items-center justify-between gap-2 border border-line bg-white px-4 py-2 text-sm"
            >
              <span>{`${price.provider}/${price.model}`}</span>
              <span className="text-ink/65">
                ${price.input_price} in, ${price.output_price} out
                {price.cached_price === null ? "" : `, $${price.cached_price} cached`}
              </span>
              <button className="text-signal" aria-label={`Remove price of ${price.model}`} onClick={() => remove(price)}>
                Remove
              </button>
            </li>
          ))}
        </ul>
      ) : null}
      <form
        aria-label="Add price"
        className="mt-4 grid items-end gap-3 border border-line bg-white p-5 sm:grid-cols-2 xl:grid-cols-6"
        onSubmit={(event) => {
          event.preventDefault();
          void save(event.currentTarget);
        }}
      >
        <label className="text-sm text-ink/70">
          Provider
          <select name="provider" className={`${inputClass} bg-white`}>
            {providers.map((provider) => (
              <option key={provider.id} value={provider.id}>
                {provider.name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-sm text-ink/70">
          Model
          <input name="model" className={inputClass} required />
        </label>
        {FIELDS.map(([name, label, required]) => (
          <label key={name} className="text-sm text-ink/70">
            {label}
            <input
              name={name}
              type="number"
              min="0"
              step="any"
              className={inputClass}
              required={required}
              placeholder={required ? "" : "Optional"}
            />
          </label>
        ))}
        <button className="border border-pine bg-pine px-4 py-2 text-sm text-white">Save price</button>
      </form>
      {message ? (
        <p role="status" className="mt-2 text-sm text-ink/70">
          {message}
        </p>
      ) : null}
    </section>
  );
}
