import type { ReactNode } from "react";
import { VISUAL } from "../estados";
import { TEXTOS } from "../textos";

// RN-606: enquanto a resposta chega, as citações já reconhecidas ficam como "Conferindo…".
// As posições vêm em code points (Python); aqui viram unidades UTF-16.
export function TextoConferindo({ texto, trechos }: { texto: string; trechos: [number, number][] }) {
  const mapa: number[] = [];
  let u = 0;
  for (const ch of texto) {
    mapa.push(u);
    u += ch.length;
  }
  mapa.push(u);
  const conv = (p: number) => mapa[Math.min(p, mapa.length - 1)];
  const v = VISUAL.CONFERINDO;
  const partes: ReactNode[] = [];
  let pos = 0;
  for (const [a, b] of trechos.map(([a, b]) => [conv(a), conv(b)]).sort((x, y) => x[0] - y[0])) {
    if (a < pos) continue;
    if (a > pos) partes.push(texto.slice(pos, a));
    partes.push(
      <span key={a} className={`marca marca-${v.classe}`} data-estado="CONFERINDO">
        <span className="marca-selo">
          <span aria-hidden="true">{v.icone}</span> {v.rotulo}
        </span>{" "}
        {texto.slice(a, b)}
      </span>,
    );
    pos = b;
  }
  if (pos < texto.length) partes.push(texto.slice(pos));
  return (
    <div className="texto-marcado" aria-label={TEXTOS.textoMarcado} aria-busy="true">
      {partes}
    </div>
  );
}
