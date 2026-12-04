import { useState } from "react";
import type { RespostaBase, RespostaVerificar } from "../api";
import { TEXTOS } from "../textos";
import { Detalhe } from "./Detalhe";
import { Resumo } from "./Resumo";
import { Selo } from "./Selo";
import { TextoMarcado } from "./TextoMarcado";

interface Props {
  base: RespostaBase;
  text: string; // the text the citation positions refer to
  result: RespostaVerificar;
}

// Validation result, the same in both tabs: summary (RN-607), notice (RN-604), marked text
// (RN-601, RN-502), list of citations and detail (RN-602).
export function PainelResultado({ base, text, result }: Props) {
  const [selected, setSelected] = useState<number | null>(() =>
    result.citacoes.findIndex((c) => c.estado !== "REFERENCIA_GENERICA"),
  );
  const [copied, setCopied] = useState(false);
  const c = selected !== null && selected >= 0 ? result.citacoes[selected] : null;
  const hasCorrection = result.citacoes.some((x) => x.correcao);

  const copy = async () => {
    await navigator.clipboard.writeText(result.texto_corrigido);
    setCopied(true);
  };

  return (
    <section className="resultado">
      <Resumo resumo={result.resumo} />
      <p className="aviso-resultados">{base.aviso_resultados}</p>
      {result.citacoes.length === 0 ? (
        <>
          <div className="texto-marcado">{text}</div>
          <p>{TEXTOS.semCitacoes}</p>
        </>
      ) : (
        <div className="colunas">
          <div>
            <TextoMarcado
              text={text}
              citations={result.citacoes}
              selected={selected}
              onSelect={setSelected}
            />
            {hasCorrection && (
              <p>
                <button type="button" onClick={copy}>
                  {TEXTOS.copiar}
                </button>{" "}
                {copied && <span role="status">{TEXTOS.copiado}</span>}
              </p>
            )}
            <h2>{TEXTOS.listaCitacoes}</h2>
            <ol className="lista-citacoes" aria-label={TEXTOS.listaCitacoes}>
              {result.citacoes.map((x, i) => (
                <li key={i}>
                  <button type="button" onClick={() => setSelected(i)} aria-pressed={i === selected}>
                    <Selo estado={x.estado} /> {x.trecho}
                  </button>
                </li>
              ))}
            </ol>
          </div>
          <aside>{c ? <Detalhe c={c} dataBase={result.data_base} /> : <p>{TEXTOS.escolha}</p>}</aside>
        </div>
      )}
    </section>
  );
}
