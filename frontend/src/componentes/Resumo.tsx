import type { RespostaVerificar } from "../api";
import { ORDEM } from "../estados";
import { TEXTOS } from "../textos";
import { Selo } from "./Selo";

// RN-607: count of citations by state, at the top of the result.
export function Resumo({ resumo }: { resumo: RespostaVerificar["resumo"] }) {
  return (
    <section aria-label={TEXTOS.resumo} className="resumo">
      <ul>
        {ORDEM.map((estado) => (
          <li key={estado} data-testid={`resumo-${estado}`}>
            <Selo estado={estado} /> <strong>{resumo[estado] ?? 0}</strong>
          </li>
        ))}
      </ul>
    </section>
  );
}
