import type { ReactNode } from "react";
import type { Citation } from "../api";
import { VISUAL } from "../states";
import { groupState, marks, toUtf16 } from "../marks";
import { TEXTS } from "../texts";

interface Props {
  text: string;
  citations: Citation[];
  selected: number | null;
  onSelect: (index: number) => void;
}

// RN-502: in a correction, the original shows struck through and the new one next to it.
export function Swap({ original, replacement }: { original: string; replacement: string }) {
  return (
    <>
      <del className="original" aria-label={`${TEXTS.original}: ${original}`}>
        {original}
      </del>{" "}
      <ins className="new" aria-label={`${TEXTS.new}: ${replacement}`}>
        {replacement}
      </ins>
    </>
  );
}

export function MarkedText({ text, citations: apiCitations, selected, onSelect }: Props) {
  const citations = toUtf16(text, apiCitations);
  const parts: ReactNode[] = [];
  let pos = 0;
  for (const m of marks(citations)) {
    if (m.start > pos) parts.push(text.slice(pos, m.start));
    const span = text.slice(m.start, m.end);
    const state = groupState(citations, m.indices);
    const first = citations[m.indices[0]];
    if (state === "REFERENCIA_GENERICA") {
      parts.push(span); // RN-601: no highlight
    } else {
      const v = VISUAL[state];
      // The swap goes only on the mark of the correction's span (in T5, the quoted text).
      const c0 = m.indices.length === 1 ? first.correcao : null;
      const corr = c0 && c0.inicio === m.start && c0.fim === m.end ? c0 : null;
      const content = corr ? <Swap original={corr.original} replacement={corr.novo} /> : span;
      const active = m.indices.includes(selected ?? -1);
      parts.push(
        // span with a button role: a <button> becomes a block and breaks the text's line.
        <span
          key={`${m.kind}-${m.start}`}
          role="button"
          tabIndex={0}
          className={`mark mark-${v.className}${active ? " active" : ""}`}
          data-state={state}
          aria-pressed={active}
          onClick={() => onSelect(m.indices[0])}
          onMouseEnter={() => onSelect(m.indices[0])}
          onKeyDown={(ev) => {
            if (ev.key === "Enter" || ev.key === " ") {
              ev.preventDefault();
              onSelect(m.indices[0]);
            }
          }}
        >
          {m.kind === "citation" && (
            <span className="mark-badge">
              <span aria-hidden="true">{v.icon}</span> {v.label}
              {m.indices.length > 1 ? ` (${m.indices.length})` : ""}
            </span>
          )}{" "}
          {content}
        </span>,
      );
    }
    pos = m.end;
  }
  if (pos < text.length) parts.push(text.slice(pos));
  return (
    <div className="marked-text" aria-label={TEXTS.markedText}>
      {parts}
    </div>
  );
}
