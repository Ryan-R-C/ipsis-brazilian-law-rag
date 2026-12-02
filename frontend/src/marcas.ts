import type { Citacao, Estado } from "./api";

export interface Marca {
  inicio: number;
  fim: number;
  indices: number[]; // citações que dividem o trecho (itens de lista)
  tipo: "citacao" | "texto_citado";
}

const GRAVIDADE: Record<Estado, number> = {
  DIVERGENTE: 4,
  CORRIGIDA: 3,
  FORA_DA_BASE: 2,
  CONFERIDA: 1,
  REFERENCIA_GENERICA: 0,
};

/** Estado mostrado num trecho com vários itens: o que pede mais atenção. */
export function estadoDoGrupo(citacoes: Citacao[], indices: number[]): Estado {
  return indices
    .map((i) => citacoes[i].estado)
    .reduce((a, b) => (GRAVIDADE[b] > GRAVIDADE[a] ? b : a));
}

/** Trechos a marcar no texto, em ordem e sem sobreposição. A correção do T5 marca o texto
 * entre aspas, à parte do trecho da citação. */
export function marcas(citacoes: Citacao[]): Marca[] {
  const porChave = new Map<string, Marca>();
  citacoes.forEach((c, i) => {
    const chave = `${c.inicio}:${c.fim}`;
    const m = porChave.get(chave) ?? { inicio: c.inicio, fim: c.fim, indices: [], tipo: "citacao" };
    m.indices.push(i);
    porChave.set(chave, m);
    const corr = c.correcao;
    if (corr && (corr.inicio !== c.inicio || corr.fim !== c.fim)) {
      porChave.set(`t${i}`, { inicio: corr.inicio, fim: corr.fim, indices: [i], tipo: "texto_citado" });
    }
  });
  const ordenadas = [...porChave.values()].sort((a, b) => a.inicio - b.inicio || b.fim - a.fim);
  const saida: Marca[] = [];
  let fim = 0;
  for (const m of ordenadas) {
    if (m.inicio < fim) continue; // sobreposta: a citação continua na lista abaixo do texto
    saida.push(m);
    fim = m.fim;
  }
  return saida;
}

/** Quantos caracteres o backend conta (code points, como `len()` no Python). */
export function contarCaracteres(texto: string): number {
  let n = 0;
  for (const _ of texto) n++;
  return n;
}

/** As posições da API são em code points; `String.slice` usa unidades UTF-16. Um emoji antes
 * de uma citação deslocaria as marcas sem esta conversão. */
export function paraUtf16(texto: string, citacoes: Citacao[]): Citacao[] {
  const mapa: number[] = [];
  let u = 0;
  for (const ch of texto) {
    mapa.push(u);
    u += ch.length;
  }
  mapa.push(u);
  const conv = (p: number) => mapa[Math.min(p, mapa.length - 1)];
  return citacoes.map((c) => ({
    ...c,
    inicio: conv(c.inicio),
    fim: conv(c.fim),
    correcao: c.correcao ? { ...c.correcao, inicio: conv(c.correcao.inicio), fim: conv(c.correcao.fim) } : null,
  }));
}
