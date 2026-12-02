import type { Estado } from "./api";

// RN-601: cor, ícone e rótulo; a cor nunca aparece sozinha.
export const VISUAL: Record<Estado | "CONFERINDO", { rotulo: string; icone: string; classe: string }> = {
  CONFERIDA: { rotulo: "Conferida", icone: "✓", classe: "conferida" },
  CORRIGIDA: { rotulo: "Corrigida", icone: "✎", classe: "corrigida" },
  DIVERGENTE: { rotulo: "Divergente", icone: "!", classe: "divergente" },
  FORA_DA_BASE: { rotulo: "Fora da base", icone: "○", classe: "fora" },
  REFERENCIA_GENERICA: { rotulo: "Referência genérica", icone: "", classe: "generica" },
  CONFERINDO: { rotulo: "Conferindo…", icone: "…", classe: "conferindo" },
};

export const ORDEM: Estado[] = [
  "CONFERIDA",
  "CORRIGIDA",
  "DIVERGENTE",
  "FORA_DA_BASE",
  "REFERENCIA_GENERICA",
];
