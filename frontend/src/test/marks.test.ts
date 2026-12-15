import "@testing-library/jest-dom/vitest";
import { describe, expect, it } from "vitest";
import type { Citation } from "../api";
import { countCharacters, toUtf16 } from "../marks";

// Stage 6 review finding: positions in code points (backend) against UTF-16 (JS).
describe("API positions", () => {
  const text = "📌 Veja o art. 1 do XX “frase” 📌 fim";
  const cp = [...text];
  const start = cp.join("").indexOf("art.") - 1; // one emoji (2 UTF-16 units) before
  const span = "art. 1 do XX";
  const c = {
    inicio: start,
    fim: start + span.length,
    correcao: { original: "frase", novo: "outra", motivo: "T5", dispositivo_id: "XX:art1", inicio: cp.indexOf("“") + 1, fim: cp.indexOf("”") },
  } as unknown as Citation;

  it("rn505: converts the positions to UTF-16", () => {
    const [u] = toUtf16(text, [c]);
    expect(text.slice(u.inicio, u.fim)).toBe(span);
    expect(text.slice(u.correcao!.inicio, u.correcao!.fim)).toBe("frase");
  });

  it("rn704: counts characters like the backend", () => {
    expect(countCharacters("📌ab")).toBe(3);
    expect("📌ab".length).toBe(4);
  });
});
