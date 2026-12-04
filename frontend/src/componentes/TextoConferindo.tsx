import type { ReactNode } from "react";
import { VISUAL } from "../estados";
import { TEXTOS } from "../textos";

// RN-606: while the answer streams in, the citations already recognized show as "Conferindo…".
// Positions come in code points (Python); here they become UTF-16 units.
export function TextoConferindo({ text, spans }: { text: string; spans: [number, number][] }) {
  const map: number[] = [];
  let u = 0;
  for (const ch of text) {
    map.push(u);
    u += ch.length;
  }
  map.push(u);
  const toUtf16 = (p: number) => map[Math.min(p, map.length - 1)];
  const v = VISUAL.CONFERINDO;
  const parts: ReactNode[] = [];
  let pos = 0;
  for (const [a, b] of spans.map(([a, b]) => [toUtf16(a), toUtf16(b)]).sort((x, y) => x[0] - y[0])) {
    if (a < pos) continue;
    if (a > pos) parts.push(text.slice(pos, a));
    parts.push(
      <span key={a} className={`marca marca-${v.classe}`} data-estado="CONFERINDO">
        <span className="marca-selo">
          <span aria-hidden="true">{v.icone}</span> {v.rotulo}
        </span>{" "}
        {text.slice(a, b)}
      </span>,
    );
    pos = b;
  }
  if (pos < text.length) parts.push(text.slice(pos));
  return (
    <div className="texto-marcado" aria-label={TEXTOS.textoMarcado} aria-busy="true">
      {parts}
    </div>
  );
}
