// Interface texts that do not come from the API; they stay in Portuguese. RN-605: no
// "garantido", "100%", "validado juridicamente" or "sem erros".
export const TEXTS = {
  title: "Ipsis",
  motto: "toda citação, ipsis litteris",
  askTab: "Perguntar",
  verifyTab: "Verificar texto",
  unavailable: "desligado",
  inputLabel: "Texto para verificar",
  rulesOnly: "O LLM está desligado: as citações são extraídas só por regras.",
  questionLabel: "Sua pergunta",
  questionPlaceholder: "Pergunte sobre a Constituição, o Código Civil, o CPC ou a LGPD.",
  askButton: "Perguntar",
  generating: "Gerando a resposta…",
  regenerating:
    "A resposta tinha citações divergentes. Gerando outra versão com as explicações e os textos oficiais…",
  keptEarlier: (v: number) =>
    `Ficou a versão ${v}, que tinha menos citações divergentes que a regenerada.`,
  regeneratedVersion: "Esta é a versão regenerada da resposta.",
  regenerationFailed: (v: number) => `A regeneração não foi concluída. Ficou a versão ${v}.`,
  streamInterrupted: "A resposta foi interrompida antes de ser conferida. Tente de novo.",
  answer: "Resposta",
  history: "Histórico (só neste navegador)",
  noHistory: "Nenhuma pergunta guardada.",
  clearHistory: "Apagar histórico",
  historyCleared: "Histórico apagado.",
  placeholder: "Cole aqui um texto com citações de lei.",
  verifyButton: "Verificar",
  checking: "Conferindo…",
  baseDate: "Data da base",
  summary: "Citações por estado",
  markedText: "Texto com as citações marcadas",
  citationList: "Citações",
  noCitations: "Nenhuma citação encontrada no texto.",
  copy: "Copiar texto com as correções",
  copied: "Copiado.",
  detail: "Detalhe da citação",
  choose: "Escolha uma citação para ver o detalhe.",
  officialText: "Texto oficial",
  source: "Ver na fonte oficial",
  errors: "Erros",
  warnings: "Avisos",
  correction: "Correção",
  original: "Original",
  new: "Novo",
  candidates: "Candidatos",
  omitted: (n: number) => `Mais ${n} dispositivos na fonte.`,
  accept: "Aceitar correção",
  reportCorrection: "Reportar correção errada",
  recorded: "Registrado. Obrigado.",
  characters: (n: number, limite: number) => `${n.toLocaleString("pt-BR")} de ${limite.toLocaleString("pt-BR")} caracteres`,
  status: { VIGENTE: "vigente", REVOGADO: "revogado", VETADO: "vetado" } as Record<string, string>,
};

export function formatDate(iso: string | null): string {
  if (!iso) return "—";
  const [year, month, day] = iso.split("-");
  return `${day}/${month}/${year}`;
}
