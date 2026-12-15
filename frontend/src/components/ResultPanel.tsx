import { useState } from "react";
import type { BaseResponse, VerifyResponse } from "../api";
import { TEXTS } from "../texts";
import { Badge } from "./Badge";
import { Detail } from "./Detail";
import { MarkedText } from "./MarkedText";
import { Summary } from "./Summary";

interface Props {
  base: BaseResponse;
  text: string; // the text the citation positions refer to
  result: VerifyResponse;
}

// Validation result, the same in both tabs: summary (RN-607), notice (RN-604), marked text
// (RN-601, RN-502), list of citations and detail (RN-602).
export function ResultPanel({ base, text, result }: Props) {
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
    <section className="result">
      <Summary summary={result.resumo} />
      <p className="results-notice">{base.aviso_resultados}</p>
      {result.citacoes.length === 0 ? (
        <>
          <div className="marked-text">{text}</div>
          <p>{TEXTS.noCitations}</p>
        </>
      ) : (
        <div className="columns">
          <div>
            <MarkedText
              text={text}
              citations={result.citacoes}
              selected={selected}
              onSelect={setSelected}
            />
            {hasCorrection && (
              <p>
                <button type="button" onClick={copy}>
                  {TEXTS.copy}
                </button>{" "}
                {copied && <span role="status">{TEXTS.copied}</span>}
              </p>
            )}
            <h2>{TEXTS.citationList}</h2>
            <ol className="citation-list" aria-label={TEXTS.citationList}>
              {result.citacoes.map((x, i) => (
                <li key={i}>
                  <button type="button" onClick={() => setSelected(i)} aria-pressed={i === selected}>
                    <Badge state={x.estado} /> {x.trecho}
                  </button>
                </li>
              ))}
            </ol>
          </div>
          <aside>{c ? <Detail c={c} baseDate={result.data_base} /> : <p>{TEXTS.choose}</p>}</aside>
        </div>
      )}
    </section>
  );
}
