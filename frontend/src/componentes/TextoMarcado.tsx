import type { ReactNode } from "react";
import type { Citacao } from "../api";
import { VISUAL } from "../estados";
import { estadoDoGrupo, marcas, paraUtf16 } from "../marcas";
import { TEXTOS } from "../textos";

interface Props {
  texto: string;
  citacoes: Citacao[];
  selecionada: number | null;
  aoSelecionar: (indice: number) => void;
}

// RN-502: na correção, o original aparece riscado e o novo ao lado.
export function Troca({ original, novo }: { original: string; novo: string }) {
  return (
    <>
      <del className="original" aria-label={`${TEXTOS.original}: ${original}`}>
        {original}
      </del>{" "}
      <ins className="novo" aria-label={`${TEXTOS.novo}: ${novo}`}>
        {novo}
      </ins>
    </>
  );
}

export function TextoMarcado({ texto, citacoes: originais, selecionada, aoSelecionar }: Props) {
  const citacoes = paraUtf16(texto, originais);
  const partes: ReactNode[] = [];
  let pos = 0;
  for (const m of marcas(citacoes)) {
    if (m.inicio > pos) partes.push(texto.slice(pos, m.inicio));
    const trecho = texto.slice(m.inicio, m.fim);
    const estado = estadoDoGrupo(citacoes, m.indices);
    const primeira = citacoes[m.indices[0]];
    if (estado === "REFERENCIA_GENERICA") {
      partes.push(trecho); // RN-601: sem destaque
    } else {
      const v = VISUAL[estado];
      // A troca entra só na marca do intervalo da correção (no T5, o texto entre aspas).
      const c0 = m.indices.length === 1 ? primeira.correcao : null;
      const corr = c0 && c0.inicio === m.inicio && c0.fim === m.fim ? c0 : null;
      const conteudo = corr ? <Troca original={corr.original} novo={corr.novo} /> : trecho;
      const ativa = m.indices.includes(selecionada ?? -1);
      partes.push(
        // span com papel de botão: um <button> vira bloco e quebra a linha do texto.
        <span
          key={`${m.tipo}-${m.inicio}`}
          role="button"
          tabIndex={0}
          className={`marca marca-${v.classe}${ativa ? " ativa" : ""}`}
          data-estado={estado}
          aria-pressed={ativa}
          onClick={() => aoSelecionar(m.indices[0])}
          onMouseEnter={() => aoSelecionar(m.indices[0])}
          onKeyDown={(ev) => {
            if (ev.key === "Enter" || ev.key === " ") {
              ev.preventDefault();
              aoSelecionar(m.indices[0]);
            }
          }}
        >
          {m.tipo === "citacao" && (
            <span className="marca-selo">
              <span aria-hidden="true">{v.icone}</span> {v.rotulo}
              {m.indices.length > 1 ? ` (${m.indices.length})` : ""}
            </span>
          )}{" "}
          {conteudo}
        </span>,
      );
    }
    pos = m.fim;
  }
  if (pos < texto.length) partes.push(texto.slice(pos));
  return (
    <div className="texto-marcado" aria-label={TEXTOS.textoMarcado}>
      {partes}
    </div>
  );
}
