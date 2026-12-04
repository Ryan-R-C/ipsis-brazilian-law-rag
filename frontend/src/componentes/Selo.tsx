import type { Estado } from "../api";
import { VISUAL } from "../estados";

// RN-601: icon and label always next to the color.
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
