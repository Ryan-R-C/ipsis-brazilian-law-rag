import type { State } from "../api";
import { VISUAL } from "../states";

// RN-601: icon and label always next to the color.
export function Badge({ state }: { state: State | "CONFERINDO" }) {
  const v = VISUAL[state];
  return (
    <span className={`badge badge-${v.className}`} data-state={state}>
      {v.icon && (
        <span className="badge-icon" aria-hidden="true">
          {v.icon}
        </span>
      )}
      <span className="badge-label">{v.label}</span>
    </span>
  );
}
