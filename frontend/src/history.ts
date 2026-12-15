import type { VerifyResponse } from "./api";

// RN-705: with no login, the history stays only in the browser and the user can clear it. Only
// Ask mode goes in: a text pasted in Verificar texto may hold client data (RN-702).
export interface HistoryItem {
  date: string; // ISO
  question: string;
  text: string;
  response: VerifyResponse;
}

// The stored items keep their Portuguese keys: they are data already saved in browsers.
interface StoredItem {
  data: string;
  pergunta: string;
  texto: string;
  resposta: VerifyResponse;
}

const toStored = (i: HistoryItem): StoredItem => ({
  data: i.date,
  pergunta: i.question,
  texto: i.text,
  resposta: i.response,
});

const fromStored = (s: StoredItem): HistoryItem => ({
  date: s.data,
  question: s.pergunta,
  text: s.texto,
  response: s.resposta,
});

const STORAGE_KEY = "ipsis.historico.v1";
export const MAX_HISTORY = 20;

export function readHistory(): HistoryItem[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    const items = raw ? (JSON.parse(raw) as unknown) : [];
    return Array.isArray(items) ? (items as StoredItem[]).map(fromStored) : [];
  } catch {
    return []; // storage blocked or corrupted: carry on without history
  }
}

export function saveToHistory(item: HistoryItem): HistoryItem[] {
  const items = [item, ...readHistory()].slice(0, MAX_HISTORY);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(items.map(toStored)));
  } catch {
    // no space or blocked: the history stays only on this page
  }
  return items;
}

export function clearHistory(): void {
  try {
    localStorage.removeItem(STORAGE_KEY);
  } catch {
    // nothing to clear
  }
}
