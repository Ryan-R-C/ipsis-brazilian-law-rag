import type { Citacao, Estado } from "./api";

export interface Marca {
  start: number;
  end: number;
  indices: number[]; // citations that share the span (list items)
  kind: "citation" | "quoted_text";
}

const SEVERITY: Record<Estado, number> = {
  DIVERGENTE: 4,
  CORRIGIDA: 3,
  FORA_DA_BASE: 2,
  CONFERIDA: 1,
  REFERENCIA_GENERICA: 0,
};

/** State shown on a span with several items: the one that needs the most attention. */
export function estadoDoGrupo(citacoes: Citacao[], indices: number[]): Estado {
  return indices
    .map((i) => citacoes[i].estado)
    .reduce((a, b) => (SEVERITY[b] > SEVERITY[a] ? b : a));
}

/** Spans to mark in the text, in order and without overlap. The T5 correction marks the quoted
 * text, apart from the citation's span. */
export function marcas(citacoes: Citacao[]): Marca[] {
  const byKey = new Map<string, Marca>();
  citacoes.forEach((c, i) => {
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
  const out: Marca[] = [];
  let end = 0;
  for (const m of sorted) {
    if (m.start < end) continue; // overlapping: the citation stays in the list below the text
    out.push(m);
    end = m.end;
  }
  return out;
}

/** How many characters the backend counts (code points, like Python's `len()`). */
export function contarCaracteres(texto: string): number {
  let n = 0;
  for (const _ of texto) n++;
  return n;
}

/** API positions are in code points; `String.slice` uses UTF-16 units. Without this conversion,
 * an emoji before a citation would shift the marks. */
export function paraUtf16(texto: string, citacoes: Citacao[]): Citacao[] {
  const map: number[] = [];
  let u = 0;
  for (const ch of texto) {
    map.push(u);
    u += ch.length;
  }
  map.push(u);
  const convert = (p: number) => map[Math.min(p, map.length - 1)];
  return citacoes.map((c) => ({
    ...c,
    inicio: convert(c.inicio),
    fim: convert(c.fim),
    correcao: c.correcao
      ? { ...c.correcao, inicio: convert(c.correcao.inicio), fim: convert(c.correcao.fim) }
      : null,
  }));
}
