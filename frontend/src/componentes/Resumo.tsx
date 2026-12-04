import type { Estado } from "../api";
import { ORDEM } from "../estados";
import { TEXTOS } from "../textos";
import { Selo } from "./Selo";

// RN-607: contagem de citações por estado, no topo do resultado.
export function Resumo({ resumo }: { resumo: Record<Estado, number> }) {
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
