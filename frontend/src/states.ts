import type { State } from "./api";

// RN-601: color, icon and label; the color never shows alone. The class suffixes follow the RN
// state names.
export const VISUAL: Record<State | "CONFERINDO", { label: string; icon: string; className: string }> = {
  CONFERIDA: { label: "Conferida", icon: "✓", className: "conferida" },
  CORRIGIDA: { label: "Corrigida", icon: "✎", className: "corrigida" },
  DIVERGENTE: { label: "Divergente", icon: "!", className: "divergente" },
  FORA_DA_BASE: { label: "Fora da base", icon: "○", className: "fora" },
  REFERENCIA_GENERICA: { label: "Referência genérica", icon: "", className: "generica" },
  CONFERINDO: { label: "Conferindo…", icon: "…", className: "conferindo" },
};

export const STATE_ORDER: State[] = [
  "CONFERIDA",
  "CORRIGIDA",
  "DIVERGENTE",
  "FORA_DA_BASE",
  "REFERENCIA_GENERICA",
];
