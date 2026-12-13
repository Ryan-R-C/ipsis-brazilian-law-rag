import type { RespostaVerificar } from "./api";

// RN-705: with no login, the history stays only in the browser and the user can clear it. Only
// Perguntar mode goes in: a text pasted in Verificar texto may hold client data (RN-702).
export interface ItemHistorico {
  data: string; // ISO
  pergunta: string;
  texto: string;
  resposta: RespostaVerificar;
}

const STORAGE_KEY = "ipsis.historico.v1";
export const MAX_HISTORICO = 20;

export function lerHistorico(): ItemHistorico[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const items = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(items) ? (items as ItemHistorico[]) : [];
  } catch {
    return []; // storage blocked or corrupted: carry on without history
  }
}

export function guardarNoHistorico(item: ItemHistorico): ItemHistorico[] {
  const items = [item, ...lerHistorico()].slice(0, MAX_HISTORICO);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items));
  } catch {
    // no space or blocked: the history stays only on this page
  }
  return items;
}

export function apagarHistorico(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // nothing to clear
  }
}
