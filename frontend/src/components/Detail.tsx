import { useState } from "react";
import { report, type Action, type Citation, type ProvisionDetail } from "../api";
import { formatDate, TEXTS } from "../texts";
import { Badge } from "./Badge";
import { Swap } from "./MarkedText";

function OfficialText({ d }: { d: ProvisionDetail }) {
  return (
    <div className="official-text">
      <p className="written-provision">
        <strong>{d.escrito}</strong> · {TEXTS.status[d.status] ?? d.status}
      </p>
      <div className="lines">
        {d.linhas.map((l) => (
          <p key={l.id} style={{ marginLeft: `${l.nivel * 1.25}rem` }}>
            <span className="label">{l.rotulo}</span> {l.texto}
          </p>
        ))}
        {d.linhas_omitidas > 0 && <p className="omitted">{TEXTS.omitted(d.linhas_omitidas)}</p>}
      </div>
      <a href={d.url_fonte} target="_blank" rel="noreferrer">
        {TEXTS.source}
      </a>
    </div>
  );
}

function Report({ c }: { c: Citation }) {
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async (action: Action) => {
    try {
      await report(c, action);
      setSent(true);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  if (sent) return <p role="status">{TEXTS.recorded}</p>;
  return (
    <div className="report">
      <button type="button" onClick={() => send("ACEITAR")}>
        {TEXTS.accept}
      </button>
      <button type="button" onClick={() => send("REPORTAR")}>
        {TEXTS.reportCorrection}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

// RN-602: official text, link to the source, base date, errors, correction and candidates.
export function Detail({ c, baseDate }: { c: Citation; baseDate: string | null }) {
  return (
    <article className="detail" aria-label={TEXTS.detail}>
      <header>
        <Badge state={c.estado} /> <span className="span">{c.trecho}</span>
      </header>
      <p className="explanation">{c.explicacao}</p>
      {c.erros.length > 0 && (
        <p>
          <strong>{TEXTS.errors}:</strong> {c.erros.map((e) => e.nome).join(", ")}
        </p>
      )}
      {c.avisos.length > 0 && (
        <p>
          <strong>{TEXTS.warnings}:</strong> {c.avisos.map((a) => a.nome).join(", ")}
        </p>
      )}
      {c.correcao && (
        <div className="correction">
          <strong>{TEXTS.correction}:</strong>{" "}
          <Swap original={c.correcao.original} replacement={c.correcao.novo} />
          <Report key={`${c.inicio}-${c.correcao.dispositivo_id}`} c={c} />
        </div>
      )}
      {c.dispositivo && (
        <section>
          <h3>{TEXTS.officialText}</h3>
          <OfficialText d={c.dispositivo} />
        </section>
      )}
      {c.candidatos.length > 0 && (
        <section>
          <h3>{TEXTS.candidates}</h3>
          {c.candidatos.map((d) => (
            <details key={d.id}>
              <summary>{d.escrito}</summary>
              <OfficialText d={d} />
            </details>
          ))}
        </section>
      )}
      <p className="detail-base-date">
        {TEXTS.baseDate}: {formatDate(baseDate)}
      </p>
    </article>
  );
}
