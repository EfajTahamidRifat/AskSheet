"use client";

import { useCallback, useEffect, useState } from "react";
import { Setup } from "@/components/Setup";
import { Splash } from "@/components/Splash";
import { Workspace } from "@/components/Workspace";
import { api, type About, type Config, type ProviderChoice } from "@/lib/api";

type Stage = "splash" | "setup" | "workspace";

type Active = { id: string; providerLabel: string; model: string };

export default function Home() {
  const [stage, setStage] = useState<Stage>("splash");
  const [about, setAbout] = useState<About | null>(null);
  const [config, setConfig] = useState<Config | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const [active, setActive] = useState<Active | null>(null);

  const load = useCallback(async () => {
    setLoadError(null);
    try {
      const [a, c] = await Promise.all([api.about(), api.config()]);
      setAbout(a);
      setConfig(c);
    } catch (e) {
      setLoadError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  async function start(choice: ProviderChoice | undefined) {
    if (!config) return;
    setStarting(true);
    setStartError(null);
    try {
      const session = await api.startSession(choice);
      const providerId = choice?.provider || config.provider;
      const label = config.providers.find((p) => p.id === providerId)?.label ?? providerId;
      setActive({ id: session.session_id, providerLabel: label, model: choice?.model || config.model || "" });
      setStage("workspace");
    } catch (e) {
      setStartError((e as Error).message);
    } finally {
      setStarting(false);
    }
  }

  async function newSession() {
    if (active) {
      api.closeSession(active.id).catch(() => undefined);
    }
    setActive(null);
    setStage("setup");
  }

  if (stage === "splash" || !config) {
    return (
      <Splash
        about={about}
        loading={!config && !loadError}
        error={loadError}
        onRetry={load}
        onContinue={() => setStage("setup")}
      />
    );
  }

  if (stage === "setup" || !active) {
    return <Setup config={config} busy={starting} error={startError} onStart={start} />;
  }

  return (
    <Workspace
      key={active.id}
      about={about}
      config={config}
      sessionId={active.id}
      providerLabel={active.providerLabel}
      modelName={active.model}
      onNewSession={newSession}
    />
  );
}
