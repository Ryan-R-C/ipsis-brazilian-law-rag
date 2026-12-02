import { useState } from "react";
import type { RespostaBase, RespostaVerificar } from "../api";
import { TEXTOS } from "../textos";
import { Detalhe } from "./Detalhe";
import { Resumo } from "./Resumo";
import { Selo } from "./Selo";
import { TextoMarcado } from "./TextoMarcado";

interface Props {
  base: RespostaBase;
  texto: string; // o texto em que as posições das citações se apoiam
  resultado: RespostaVerificar;
}

// Resultado da validação, igual nas duas abas: resumo (RN-607), aviso (RN-604), texto marcado
// (RN-601, RN-502), lista de citações e detalhe (RN-602).
export function PainelResultado({ base, texto, resultado }: Props) {
  const [selecionada, setSelecionada] = useState<number | null>(() =>
    resultado.citacoes.findIndex((c) => c.estado !== "REFERENCIA_GENERICA"),
  );
  const [copiado, setCopiado] = useState(false);
  const c = selecionada !== null && selecionada >= 0 ? resultado.citacoes[selecionada] : null;
  const temCorrecao = resultado.citacoes.some((x) => x.correcao);

  const copiar = async () => {
    await navigator.clipboard.writeText(resultado.texto_corrigido);
    setCopiado(true);
  };

  return (
    <section className="resultado">
      <Resumo resumo={resultado.resumo} />
      <p className="aviso-resultados">{base.aviso_resultados}</p>
      {resultado.citacoes.length === 0 ? (
        <>
          <div className="texto-marcado">{texto}</div>
          <p>{TEXTOS.semCitacoes}</p>
        </>
      ) : (
        <div className="colunas">
          <div>
            <TextoMarcado
              texto={texto}
              citacoes={resultado.citacoes}
              selecionada={selecionada}
              aoSelecionar={setSelecionada}
            />
            {temCorrecao && (
              <p>
                <button type="button" onClick={copiar}>
                  {TEXTOS.copiar}
                </button>{" "}
                {copiado && <span role="status">{TEXTOS.copiado}</span>}
              </p>
            )}
            <h2>{TEXTOS.listaCitacoes}</h2>
            <ol className="lista-citacoes" aria-label={TEXTOS.listaCitacoes}>
              {resultado.citacoes.map((x, i) => (
                <li key={i}>
                  <button type="button" onClick={() => setSelecionada(i)} aria-pressed={i === selecionada}>
                    <Selo estado={x.estado} /> {x.trecho}
                  </button>
                </li>
              ))}
            </ol>
          </div>
          <aside>{c ? <Detalhe c={c} dataBase={resultado.data_base} /> : <p>{TEXTOS.escolha}</p>}</aside>
        </div>
      )}
    </section>
  );
}
