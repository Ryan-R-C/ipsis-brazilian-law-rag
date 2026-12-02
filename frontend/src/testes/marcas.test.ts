import { describe, expect, it } from "vitest";
import type { Citacao } from "../api";
import { contarCaracteres, paraUtf16 } from "../marcas";

// Achado da revisão da etapa 6: posições em code points (backend) contra UTF-16 (JS).
describe("posições da API", () => {
  const texto = "📌 Veja o art. 1 do XX “frase” 📌 fim";
  const cp = [...texto];
  const ini = cp.join("").indexOf("art.") - 1; // um emoji (2 unidades UTF-16) antes
  const trecho = "art. 1 do XX";
  const c = {
    inicio: ini,
    fim: ini + trecho.length,
    correcao: { original: "frase", novo: "outra", motivo: "T5", dispositivo_id: "XX:art1", inicio: cp.indexOf("“") + 1, fim: cp.indexOf("”") },
  } as unknown as Citacao;

  it("rn505: converte as posições para UTF-16", () => {
    const [u] = paraUtf16(texto, [c]);
    expect(texto.slice(u.inicio, u.fim)).toBe(trecho);
    expect(texto.slice(u.correcao!.inicio, u.correcao!.fim)).toBe("frase");
  });

  it("rn704: conta caracteres como o backend", () => {
    expect(contarCaracteres("📌ab")).toBe(3);
    expect("📌ab".length).toBe(4);
  });
});
