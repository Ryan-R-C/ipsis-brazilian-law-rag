import { useState } from "react";
import { reportar, type Acao, type Citacao, type DispositivoDetalhe } from "../api";
import { formatarData, TEXTOS } from "../textos";
import { Selo } from "./Selo";
import { Troca } from "./TextoMarcado";

function TextoOficial({ d }: { d: DispositivoDetalhe }) {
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

function Reporte({ c }: { c: Citacao }) {
  const [feito, setFeito] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const enviar = async (acao: Acao) => {
    try {
      await reportar(c, acao);
      setFeito(true);
    } catch (e) {
      setErro((e as Error).message);
    }
  };
  if (feito) return <p role="status">{TEXTOS.registrado}</p>;
  return (
    <div className="reporte">
      <button type="button" onClick={() => enviar("ACEITAR")}>
        {TEXTOS.aceitar}
      </button>
      <button type="button" onClick={() => enviar("REPORTAR")}>
        {TEXTOS.reportarCorrecao}
      </button>
      {erro && <p role="alert">{erro}</p>}
    </div>
  );
}

// RN-602: texto oficial, link para a fonte, data da base, erros, correção e candidatos.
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
          <Reporte key={`${c.inicio}-${c.correcao.dispositivo_id}`} c={c} />
        </div>
      )}
      {c.dispositivo && (
        <section>
          <h3>{TEXTOS.textoOficial}</h3>
          <TextoOficial d={c.dispositivo} />
        </section>
      )}
      {c.candidatos.length > 0 && (
        <section>
          <h3>{TEXTOS.candidatos}</h3>
          {c.candidatos.map((d) => (
            <details key={d.id}>
              <summary>{d.escrito}</summary>
              <TextoOficial d={d} />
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
