"use client";

import { useEffect, useRef, useState } from "react";
import { api, type About, type Config, type Exchange } from "@/lib/api";
import { Markdown } from "@/lib/markdown";
import { Logo } from "./Logo";

type Props = {
  about: About | null;
  config: Config;
  sessionId: string;
  providerLabel: string;
  modelName: string;
  onNewSession: () => void;
};

const EXAMPLES = [
  "Give me a quick summary of this data.",
  "Which are the top 10 rows by the main value? Show a bar chart.",
  "Show the trend over time as a line chart.",
  "Are there any unusual values or outliers?",
];

const IMAGE = /\.(png|jpe?g|gif|svg|webp)$/i;

type Pending = { question: string; startedAt: number };

export function Workspace({ about, config, sessionId, providerLabel, modelName, onNewSession }: Props) {
  const [files, setFiles] = useState<string[]>([]);
  const [history, setHistory] = useState<Exchange[]>([]);
  const [question, setQuestion] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [elapsed, setElapsed] = useState(0);
  const [uploading, setUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const bottom = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!pending) return;
    const timer = window.setInterval(() => setElapsed(Math.round((Date.now() - pending.startedAt) / 1000)), 500);
    return () => window.clearInterval(timer);
  }, [pending]);

  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [history.length, pending]);

  async function upload(list: FileList | File[] | null) {
    if (!list || list.length === 0) return;
    const chosen = Array.from(list);
    const allowed = config.allowed_file_types;
    const bad = chosen.find((f) => !allowed.some((ext) => f.name.toLowerCase().endsWith(ext)));
    if (bad) {
      setError(`"${bad.name}" is not supported. Use ${allowed.join(", ")}.`);
      return;
    }
    const big = chosen.find((f) => f.size > config.max_upload_mb * 1024 * 1024);
    if (big) {
      setError(`"${big.name}" is larger than ${config.max_upload_mb} MB.`);
      return;
    }
    setError(null);
    setUploading(true);
    try {
      const res = await api.upload(sessionId, chosen);
      setFiles(res.files);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setUploading(false);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function ask(text: string) {
    const q = text.trim();
    if (!q || pending) return;
    setError(null);
    setQuestion("");
    setElapsed(0);
    setPending({ question: q, startedAt: Date.now() });
    try {
      const result = await api.ask(sessionId, q);
      setHistory((h) => [...h, result]);
    } catch (e) {
      setError((e as Error).message);
      setQuestion(q);
    } finally {
      setPending(null);
    }
  }

  const author = about?.author;
  const noFiles = files.length === 0;

  return (
    <div className="workspace">
      <header className="topbar">
        <div className="brand-row small">
          <Logo size={26} />
          <strong>AskSheet</strong>
        </div>
        <div className="topbar-right">
          <span className="badge" title="AI provider and model for this session">
            {providerLabel} · {modelName}
          </span>
          <a
            className={`btn btn-small${history.length ? "" : " disabled"}`}
            href={history.length ? api.reportUrl(sessionId, "html") : undefined}
            aria-disabled={!history.length}
          >
            Download report
          </a>
          <button className="btn btn-small btn-ghost" onClick={onNewSession}>
            New session
          </button>
        </div>
      </header>

      <aside className="sidebar">
        <section>
          <h3>Your files</h3>
          <div
            className={`dropzone${dragging ? " dragging" : ""}`}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              upload(e.dataTransfer.files);
            }}
            onClick={() => fileInput.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if (e.key === "Enter" || e.key === " ") fileInput.current?.click();
            }}
          >
            <p>{uploading ? "Uploading…" : "Drop files here or click to choose"}</p>
            <small>
              {config.allowed_file_types.join(" ")} · up to {config.max_upload_mb} MB
            </small>
            <input
              ref={fileInput}
              type="file"
              multiple
              hidden
              accept={config.allowed_file_types.join(",")}
              onChange={(e) => upload(e.target.files)}
            />
          </div>
          {files.length > 0 && (
            <ul className="file-list">
              {files.map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ul>
          )}
        </section>

        <section>
          <h3>Try asking</h3>
          <div className="examples">
            {EXAMPLES.map((ex) => (
              <button key={ex} className="chip" disabled={!!pending || noFiles} onClick={() => ask(ex)}>
                {ex}
              </button>
            ))}
          </div>
        </section>

        <section className="sidebar-footer">
          <p className="muted small">
            Made by{" "}
            <a href={author?.portfolio ?? "https://efajtahamid.monster"} target="_blank" rel="noreferrer">
              {author?.name ?? "Efaj Tahamid Rifat"}
            </a>{" "}
            ·{" "}
            <a href={`mailto:${author?.email ?? "efajtahamid@gmail.com"}?subject=Custom%20AI%20data%20tool`}>Hire me</a>
          </p>
          {config.kernel_mode === "local" && (
            <p className="muted small">Local mode: analysis code runs on this server.</p>
          )}
        </section>
      </aside>

      <main className="chat">
        <div className="thread">
          {history.length === 0 && !pending && (
            <div className="empty">
              <h2>{noFiles ? "Start by adding a file" : "Ask your first question"}</h2>
              <p className="muted">
                {noFiles
                  ? "Upload a CSV or Excel file on the left. Your data stays on your AskSheet server."
                  : `You added ${files.join(", ")}. Ask anything about it in plain English.`}
              </p>
            </div>
          )}

          {history.map((ex, n) => (
            <article key={n} className="turn">
              <p className="bubble user">{ex.question}</p>
              <div className={`bubble answer${ex.status === "failed" ? " failed" : ""}`}>
                <Markdown text={ex.answer || "No answer came back."} />
                {ex.artifacts.length > 0 && (
                  <div className="artifacts">
                    {ex.artifacts.map((a) =>
                      IMAGE.test(a.name) ? (
                        <a key={a.name} href={api.fileUrl(a.url)} target="_blank" rel="noreferrer">
                          {/* eslint-disable-next-line @next/next/no-img-element */}
                          <img src={api.fileUrl(a.url)} alt={`Chart ${a.name}`} />
                        </a>
                      ) : (
                        <a key={a.name} className="file-pill" href={api.fileUrl(a.url)}>
                          Download {a.name.replace(/^\d+_/, "")}
                        </a>
                      ),
                    )}
                  </div>
                )}
                {ex.code.length > 0 && (
                  <details className="code">
                    <summary>Show the code ({ex.seconds}s)</summary>
                    {ex.code.map((c, i) => (
                      <pre key={i}>
                        <code>{c}</code>
                      </pre>
                    ))}
                  </details>
                )}
              </div>
            </article>
          ))}

          {pending && (
            <article className="turn">
              <p className="bubble user">{pending.question}</p>
              <div className="bubble answer thinking" aria-live="polite">
                <span className="dots" aria-hidden="true">
                  <i />
                  <i />
                  <i />
                </span>
                Analysing your data… {elapsed}s
              </div>
            </article>
          )}
          <div ref={bottom} />
        </div>

        {error && (
          <div className="notice notice-error chat-error" role="alert">
            <p>{error}</p>
            <button className="btn btn-small btn-ghost" onClick={() => setError(null)}>
              Dismiss
            </button>
          </div>
        )}

        <form
          className="composer"
          onSubmit={(e) => {
            e.preventDefault();
            ask(question);
          }}
        >
          <textarea
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                ask(question);
              }
            }}
            placeholder={noFiles ? "Add a file first, then ask a question…" : "Ask about your data…"}
            rows={2}
            maxLength={4000}
            disabled={!!pending}
            aria-label="Your question"
          />
          <button type="submit" className="btn btn-primary" disabled={!!pending || !question.trim()}>
            {pending ? "Working…" : "Ask"}
          </button>
        </form>
      </main>
    </div>
  );
}
