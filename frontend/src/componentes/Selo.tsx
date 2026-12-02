import type { Estado } from "../api";
import { VISUAL } from "../estados";

// RN-601: ícone e rótulo sempre junto da cor.
export function Selo({ estado }: { estado: Estado | "CONFERINDO" }) {
  const v = VISUAL[estado];
  return (
    <span className={`selo selo-${v.classe}`} data-estado={estado}>
      {v.icone && (
        <span className="selo-icone" aria-hidden="true">
          {v.icone}
        </span>
      )}
      <span className="selo-rotulo">{v.rotulo}</span>
    </span>
  );
}
