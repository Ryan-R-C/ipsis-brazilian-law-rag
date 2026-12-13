import type { Citation, State } from "./api";

export interface Mark {
  start: number;
  end: number;
  indices: number[]; // citations that share the span (list items)
  kind: "citation" | "quoted_text";
}

const SEVERITY: Record<State, number> = {
  DIVERGENTE: 4,
  CORRIGIDA: 3,
  FORA_DA_BASE: 2,
  CONFERIDA: 1,
  REFERENCIA_GENERICA: 0,
};

/** State shown on a span with several items: the one that needs the most attention. */
export function groupState(citations: Citation[], indices: number[]): State {
  return indices
    .map((i) => citations[i].estado)
    .reduce((a, b) => (SEVERITY[b] > SEVERITY[a] ? b : a));
}

/** Spans to mark in the text, in order and without overlap. The T5 correction marks the quoted
 * text, apart from the citation's span. */
export function marks(citations: Citation[]): Mark[] {
  const byKey = new Map<string, Mark>();
  citations.forEach((c, i) => {
    const key = `${c.inicio}:${c.fim}`;
    const m = byKey.get(key) ?? { start: c.inicio, end: c.fim, indices: [], kind: "citation" };
    m.indices.push(i);
    byKey.set(key, m);
    const corr = c.correcao;
    if (corr && (corr.inicio !== c.inicio || corr.fim !== c.fim)) {
      byKey.set(`t${i}`, { start: corr.inicio, end: corr.fim, indices: [i], kind: "quoted_text" });
    }
  });
  const sorted = [...byKey.values()].sort((a, b) => a.start - b.start || b.end - a.end);
  const out: Mark[] = [];
  let end = 0;
  for (const m of sorted) {
    if (m.start < end) continue; // overlapping: the citation stays in the list below the text
    out.push(m);
    end = m.end;
  }
  return out;
}

/** How many characters the backend counts (code points, like Python's `len()`). */
export function countCharacters(text: string): number {
  let n = 0;
  for (const _ of text) n++;
  return n;
}

/** API positions are in code points; `String.slice` uses UTF-16 units. Without this conversion,
 * an emoji before a citation would shift the marks. */
export function toUtf16(text: string, citations: Citation[]): Citation[] {
  const map: number[] = [];
  let u = 0;
  for (const ch of text) {
    map.push(u);
    u += ch.length;
  }
  map.push(u);
  const convert = (p: number) => map[Math.min(p, map.length - 1)];
  return citations.map((c) => ({
    ...c,
    inicio: convert(c.inicio),
    fim: convert(c.fim),
    correcao: c.correcao
      ? { ...c.correcao, inicio: convert(c.correcao.inicio), fim: convert(c.correcao.fim) }
      : null,
  }));
}
