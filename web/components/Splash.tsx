"use client";

import type { About } from "@/lib/api";
import { Logo } from "./Logo";

type Props = {
  about: About | null;
  loading: boolean;
  error: string | null;
  onContinue: () => void;
  onRetry: () => void;
};

// The first loading screen. It always shows who made AskSheet.
export function Splash({ about, loading, error, onContinue, onRetry }: Props) {
  const author = about?.author;
  return (
    <main className="splash">
      <div className="splash-card">
        <div className="brand-row">
          <Logo size={44} />
          <div>
            <h1>AskSheet</h1>
            <p className="tagline">{about?.project.tagline ?? "Ask your data. Get answers."}</p>
          </div>
        </div>

        <p className="splash-intro">
          Upload an Excel or CSV file and ask questions in plain English. AskSheet plans the analysis, runs the code
          and gives you charts with a clear answer.
        </p>

        <section className="author-card" aria-label="About the maker">
          <p className="eyebrow">Made by</p>
          <p className="author-name">{author?.name ?? "Efaj Tahamid Rifat"}</p>
          <ul className="author-links">
            <li>
              <a href={`mailto:${author?.email ?? "efajtahamid@gmail.com"}`}>{author?.email ?? "efajtahamid@gmail.com"}</a>
            </li>
            <li>
              <a href={author?.portfolio ?? "https://efajtahamid.monster"} target="_blank" rel="noreferrer">
                Portfolio
              </a>
            </li>
            <li>
              <a href={author?.github ?? "https://github.com/EfajTahamidRifat"} target="_blank" rel="noreferrer">
                GitHub
              </a>
            </li>
          </ul>
          <p className="author-message">{author?.message ?? "Need a custom AI data tool for your business? Get in touch."}</p>
          <a className="btn btn-ghost btn-small" href={`mailto:${author?.email ?? "efajtahamid@gmail.com"}?subject=Custom%20AI%20data%20tool`}>
            Hire me for custom AI work
          </a>
        </section>

        {error ? (
          <div className="notice notice-error" role="alert">
            <p>{error}</p>
            <button className="btn" onClick={onRetry}>
              Try again
            </button>
          </div>
        ) : (
          <button className="btn btn-primary btn-wide" onClick={onContinue} disabled={loading}>
            {loading ? "Loading…" : "Start analysing"}
          </button>
        )}

        <p className="fineprint">
          Free and open source{about ? ` · v${about.version}` : ""} ·{" "}
          {about?.project.based_on ?? "Based on Microsoft TaskWeaver (MIT licence). Not made or endorsed by Microsoft."}
        </p>
      </div>
    </main>
  );
}
