import type { VerifyResponse } from "../api";
import { STATE_ORDER } from "../states";
import { TEXTS } from "../texts";
import { Badge } from "./Badge";

// RN-607: count of citations by state, at the top of the result.
export function Summary({ summary }: { summary: VerifyResponse["resumo"] }) {
  return (
    <section aria-label={TEXTS.summary} className="summary">
      <ul>
        {STATE_ORDER.map((state) => (
          <li key={state} data-testid={`summary-${state}`}>
            <Badge state={state} /> <strong>{summary[state] ?? 0}</strong>
          </li>
        ))}
      </ul>
    </section>
  );
}
