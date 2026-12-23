import { describe, expect, it } from "vitest";
import type { Citation, Correction, State } from "../api";
import { groupState, marks } from "../marks";

// RN-601 and RN-502: which spans of the text get a mark, and with which state. Positions only;
// no law text (RN-806).
const citation = (inicio: number, fim: number, estado: State, correcao?: Partial<Correction>) => {
  const base: Correction = { original: "o", novo: "n", motivo: "T5", dispositivo_id: "XX:art1", inicio, fim };
  return { inicio, fim, estado, correcao: correcao ? { ...base, ...correcao } : null } as unknown as Citation;
};

describe("groupState", () => {
  it("rn601: a span shared by list items shows the state that needs the most attention", () => {
    const items = [
      citation(0, 10, "CONFERIDA"),
      citation(0, 10, "DIVERGENTE"),
      citation(0, 10, "CORRIGIDA"),
      citation(0, 10, "FORA_DA_BASE"),
      citation(0, 10, "REFERENCIA_GENERICA"),
    ];
    expect(groupState(items, [0, 1, 2, 3, 4])).toBe("DIVERGENTE");
    expect(groupState(items, [0, 2, 3])).toBe("CORRIGIDA");
    expect(groupState(items, [0, 3])).toBe("FORA_DA_BASE");
    expect(groupState(items, [4, 0])).toBe("CONFERIDA");
    expect(groupState(items, [4])).toBe("REFERENCIA_GENERICA");
  });
});

describe("marks", () => {
  it("rn203: list items that share a span become one mark with every index", () => {
    const m = marks([citation(5, 20, "CONFERIDA"), citation(5, 20, "DIVERGENTE")]);
    expect(m).toEqual([{ start: 5, end: 20, indices: [0, 1], kind: "citation" }]);
  });

  it("rn502: a T5 correction also marks the quoted text, apart from the citation", () => {
    const t5 = citation(30, 40, "CORRIGIDA", { inicio: 43, fim: 60 });
    const m = marks([t5, citation(0, 10, "CONFERIDA")]);
    expect(m).toEqual([
      { start: 0, end: 10, indices: [1], kind: "citation" },
      { start: 30, end: 40, indices: [0], kind: "citation" },
      { start: 43, end: 60, indices: [0], kind: "quoted_text" },
    ]);
  });

  it("rn502: a correction on the citation's own span (T3, T4, T7) adds no second mark", () => {
    const m = marks([citation(0, 10, "CORRIGIDA", { motivo: "T3" })]);
    expect(m).toEqual([{ start: 0, end: 10, indices: [0], kind: "citation" }]);
  });

  it("marks come out in order and never overlap; the longer one wins at the same start", () => {
    const m = marks([
      citation(20, 30, "CONFERIDA"),
      citation(0, 8, "CONFERIDA"),
      citation(0, 12, "DIVERGENTE"),
      citation(10, 25, "CORRIGIDA"),
    ]);
    expect(m.map((x) => [x.start, x.end, x.indices])).toEqual([
      [0, 12, [2]],
      [20, 30, [0]],
    ]);
  });
});
