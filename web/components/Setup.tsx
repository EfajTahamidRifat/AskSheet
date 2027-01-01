"use client";

import { useEffect, useState } from "react";
import type { Config, ProviderChoice } from "@/lib/api";

const STORE_KEY = "asksheet.provider";

type Saved = { provider: string; model: string; api_key?: string };

type Props = {
  config: Config;
  busy: boolean;
  error: string | null;
  onStart: (choice: ProviderChoice | undefined) => void;
};

function loadSaved(): Saved | null {
  try {
    const raw = window.localStorage.getItem(STORE_KEY);
    return raw ? (JSON.parse(raw) as Saved) : null;
  } catch {
    return null;
  }
}

function save(value: Saved | null) {
  try {
    if (value) window.localStorage.setItem(STORE_KEY, JSON.stringify(value));
    else window.localStorage.removeItem(STORE_KEY);
  } catch {
    /* storage can be blocked; the app still works */
  }
}

// Choose the AI provider, model and key for this session.
export function Setup({ config, busy, error, onStart }: Props) {
  const [provider, setProvider] = useState(config.provider);
  const [model, setModel] = useState(config.model ?? "");
  const [apiKey, setApiKey] = useState("");
  const [remember, setRemember] = useState(false);

  useEffect(() => {
    const saved = loadSaved();
    if (saved && config.allow_user_keys) {
      setProvider(saved.provider);
      setModel(saved.model);
      if (saved.api_key) {
        setApiKey(saved.api_key);
        setRemember(true);
      }
    }
  }, [config.allow_user_keys]);

  const current = config.providers.find((p) => p.id === provider) ?? config.providers[0];
  const usingServerDefault = provider === config.provider && model === (config.model ?? "") && !apiKey;
  const hasKey = Boolean(current?.server_key || apiKey.trim());
  const canStart = !busy && model.trim().length > 0 && hasKey;

  function start() {
    if (usingServerDefault) {
      onStart(undefined);
      return;
    }
    save(remember ? { provider, model, api_key: apiKey } : { provider, model });
    onStart({ provider, model: model.trim(), api_key: apiKey.trim() });
  }

  function changeProvider(id: string) {
    setProvider(id);
    setModel(id === config.provider ? config.model ?? "" : "");
    setApiKey("");
  }

  if (!config.allow_user_keys) {
    return (
      <main className="setup">
        <div className="setup-card">
          <h2>Ready to analyse</h2>
          <p className="muted">
            This server uses <strong>{current?.label ?? config.provider}</strong>
            {config.model ? ` (${config.model})` : ""}.
          </p>
          {!config.ready && <p className="notice notice-error">{config.problem}</p>}
          {error && <p className="notice notice-error">{error}</p>}
          <button className="btn btn-primary btn-wide" disabled={!config.ready || busy} onClick={() => onStart(undefined)}>
            {busy ? "Starting…" : "Start a session"}
          </button>
        </div>
      </main>
    );
  }

  return (
    <main className="setup">
      <form
        className="setup-card"
        onSubmit={(e) => {
          e.preventDefault();
          if (canStart) start();
        }}
      >
        <h2>Choose your AI</h2>
        <p className="muted">Pick a provider and model. Use your own API key, or the server&apos;s if it has one.</p>

        <div className="provider-grid" role="radiogroup" aria-label="AI provider">
          {config.providers.map((p) => (
            <button
              type="button"
              key={p.id}
              role="radio"
              aria-checked={p.id === provider}
              className={`provider-option${p.id === provider ? " selected" : ""}`}
              onClick={() => changeProvider(p.id)}
            >
              <span>{p.label}</span>
              {p.server_key && <small>server key ready</small>}
            </button>
          ))}
        </div>

        <label className="field">
          <span>Model</span>
          <input
            value={model}
            onChange={(e) => setModel(e.target.value)}
            placeholder={`for example ${current?.example_model ?? ""}`}
            autoComplete="off"
            spellCheck={false}
          />
          <small className="muted">Model names change often. Check your provider&apos;s model list.</small>
        </label>

        <label className="field">
          <span>API key {current?.server_key ? "(optional)" : ""}</span>
          <input
            type="password"
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            placeholder={current?.server_key ? "Leave empty to use the server's key" : `Your ${current?.label} key`}
            autoComplete="off"
            spellCheck={false}
          />
          <small className="muted">Sent only to your AskSheet server and kept in memory for this session.</small>
        </label>

        <label className="check">
          <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
          <span>Remember my key on this device</span>
        </label>

        {error && (
          <p className="notice notice-error" role="alert">
            {error}
          </p>
        )}

        <button type="submit" className="btn btn-primary btn-wide" disabled={!canStart}>
          {busy ? "Starting…" : "Start a session"}
        </button>
      </form>
    </main>
  );
}
