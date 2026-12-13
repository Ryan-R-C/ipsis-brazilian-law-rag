import { useEffect, useState } from "react";
import { fetchBase, type BaseResponse } from "./api";
import { Ask } from "./components/Ask";
import { VerifyText } from "./components/VerifyText";
import { formatDate, TEXTS } from "./texts";

type Tab = "ask" | "verify";

export function App() {
  const [base, setBase] = useState<BaseResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("verify");

  useEffect(() => {
    fetchBase()
      .then((b) => {
        setBase(b);
        if (b.perguntar_disponivel) setTab("ask");
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const askEnabled = base?.perguntar_disponivel ?? false;

  return (
    <div className="page">
      <header className="top">
        <h1>
          {TEXTS.title} <small>{TEXTS.motto}</small>
        </h1>
        {/* RN-603: the base date is always visible. */}
        <p className="base-date" data-testid="base-date">
          {TEXTS.baseDate}: <strong>{formatDate(base?.data_base ?? null)}</strong>
        </p>
      </header>
      <nav className="tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "ask"}
          disabled={!askEnabled}
          onClick={() => setTab("ask")}
        >
          {TEXTS.askTab}
          {base && !askEnabled && <small> ({TEXTS.unavailable})</small>}
        </button>
        <button type="button" role="tab" aria-selected={tab === "verify"} onClick={() => setTab("verify")}>
          {TEXTS.verifyTab}
        </button>
      </nav>
      {/* RN-706: with the cap reached, the message explains what keeps working. */}
      {base?.aviso_llm && <p className="llm-notice" role="note">{base.aviso_llm}</p>}
      <main role="tabpanel">
        {error && <p role="alert" className="error">{error}</p>}
        {base && tab === "ask" && <Ask base={base} />}
        {base && tab === "verify" && <VerifyText base={base} />}
      </main>
    </div>
  );
}
