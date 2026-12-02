import type { RespostaVerificar } from "./api";

// RN-705: sem login, o histórico fica só no navegador e o usuário pode apagá-lo. Só o modo
// Perguntar entra: um texto colado no Verificar texto pode ter dados de clientes (RN-702).
export interface ItemHistorico {
  data: string; // ISO
  pergunta: string;
  texto: string;
  resposta: RespostaVerificar;
}

const CHAVE = "ipsis.historico.v1";
export const MAX_HISTORICO = 20;

export function lerHistorico(): ItemHistorico[] {
  try {
    const bruto = localStorage.getItem(CHAVE);
    const itens = bruto ? (JSON.parse(bruto) as unknown) : [];
    return Array.isArray(itens) ? (itens as ItemHistorico[]) : [];
  } catch {
    return []; // armazenamento bloqueado ou corrompido: segue sem histórico
  }
}

export function guardarNoHistorico(item: ItemHistorico): ItemHistorico[] {
  const itens = [item, ...lerHistorico()].slice(0, MAX_HISTORICO);
  try {
    localStorage.setItem(CHAVE, JSON.stringify(itens));
  } catch {
    // sem espaço ou bloqueado: o histórico fica só nesta página
  }
  return itens;
}

export function apagarHistorico(): void {
  try {
    localStorage.removeItem(CHAVE);
  } catch {
    // nada a apagar
  }
}
