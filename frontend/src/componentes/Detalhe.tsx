import { useState } from "react";
import { reportar, type Acao, type Citacao, type DispositivoDetalhe } from "../api";
import { formatarData, TEXTOS } from "../textos";
import { Selo } from "./Selo";
import { Troca } from "./TextoMarcado";

function OfficialText({ d }: { d: DispositivoDetalhe }) {
  return (
    <div className="texto-oficial">
      <p className="dispositivo-escrito">
        <strong>{d.escrito}</strong> · {TEXTOS.status[d.status] ?? d.status}
      </p>
      <div className="linhas">
        {d.linhas.map((l) => (
          <p key={l.id} style={{ marginLeft: `${l.nivel * 1.25}rem` }}>
            <span className="rotulo">{l.rotulo}</span> {l.texto}
          </p>
        ))}
        {d.linhas_omitidas > 0 && <p className="omitidas">{TEXTOS.omitidas(d.linhas_omitidas)}</p>}
      </div>
      <a href={d.url_fonte} target="_blank" rel="noreferrer">
        {TEXTOS.fonte}
      </a>
    </div>
  );
}

function Report({ c }: { c: Citacao }) {
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const send = async (action: Acao) => {
    try {
      await reportar(c, action);
      setSent(true);
    } catch (e) {
      setError((e as Error).message);
    }
  };
  if (sent) return <p role="status">{TEXTOS.registrado}</p>;
  return (
    <div className="reporte">
      <button type="button" onClick={() => send("ACEITAR")}>
        {TEXTOS.aceitar}
      </button>
      <button type="button" onClick={() => send("REPORTAR")}>
        {TEXTOS.reportarCorrecao}
      </button>
      {error && <p role="alert">{error}</p>}
    </div>
  );
}

// RN-602: official text, link to the source, base date, errors, correction and candidates.
export function Detalhe({ c, dataBase }: { c: Citacao; dataBase: string | null }) {
  return (
    <article className="detalhe" aria-label={TEXTOS.detalhe}>
      <header>
        <Selo estado={c.estado} /> <span className="trecho">{c.trecho}</span>
      </header>
      <p className="explicacao">{c.explicacao}</p>
      {c.erros.length > 0 && (
        <p>
          <strong>{TEXTOS.erros}:</strong> {c.erros.map((e) => e.nome).join(", ")}
        </p>
      )}
      {c.avisos.length > 0 && (
        <p>
          <strong>{TEXTOS.avisos}:</strong> {c.avisos.map((a) => a.nome).join(", ")}
        </p>
      )}
      {c.correcao && (
        <div className="correcao">
          <strong>{TEXTOS.correcao}:</strong> <Troca original={c.correcao.original} novo={c.correcao.novo} />
          <Report key={`${c.inicio}-${c.correcao.dispositivo_id}`} c={c} />
        </div>
      )}
      {c.dispositivo && (
        <section>
          <h3>{TEXTOS.textoOficial}</h3>
          <OfficialText d={c.dispositivo} />
        </section>
      )}
      {c.candidatos.length > 0 && (
        <section>
          <h3>{TEXTOS.candidatos}</h3>
          {c.candidatos.map((d) => (
            <details key={d.id}>
              <summary>{d.escrito}</summary>
              <OfficialText d={d} />
            </details>
          ))}
        </section>
      )}
      <p className="data-base-detalhe">
        {TEXTOS.dataBase}: {formatarData(dataBase)}
      </p>
    </article>
  );
}
