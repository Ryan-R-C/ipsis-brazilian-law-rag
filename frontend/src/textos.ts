// Interface texts that do not come from the API; they stay in Portuguese. RN-605: no
// "garantido", "100%", "validado juridicamente" or "sem erros".
export const TEXTOS = {
  titulo: "Ipsis",
  lema: "toda citação, ipsis litteris",
  abaPerguntar: "Perguntar",
  abaVerificar: "Verificar texto",
  indisponivel: "desligado",
  rotuloEntrada: "Texto para verificar",
  soRegras: "O LLM está desligado: as citações são extraídas só por regras.",
  rotuloPergunta: "Sua pergunta",
  marcadorPergunta: "Pergunte sobre a Constituição, o Código Civil, o CPC ou a LGPD.",
  botaoPerguntar: "Perguntar",
  gerando: "Gerando a resposta…",
  regenerando:
    "A resposta tinha citações divergentes. Gerando outra versão com as explicações e os textos oficiais…",
  ficouAnterior: (v: number) =>
    `Ficou a versão ${v}, que tinha menos citações divergentes que a regenerada.`,
  versaoRegenerada: "Esta é a versão regenerada da resposta.",
  regeneracaoFalhou: (v: number) => `A regeneração não foi concluída. Ficou a versão ${v}.`,
  fluxoInterrompido: "A resposta foi interrompida antes de ser conferida. Tente de novo.",
  respostaGerada: "Resposta",
  historico: "Histórico (só neste navegador)",
  semHistorico: "Nenhuma pergunta guardada.",
  apagarHistorico: "Apagar histórico",
  historicoApagado: "Histórico apagado.",
  marcador: "Cole aqui um texto com citações de lei.",
  botaoVerificar: "Verificar",
  verificando: "Conferindo…",
  dataBase: "Data da base",
  resumo: "Citações por estado",
  textoMarcado: "Texto com as citações marcadas",
  listaCitacoes: "Citações",
  semCitacoes: "Nenhuma citação encontrada no texto.",
  copiar: "Copiar texto com as correções",
  copiado: "Copiado.",
  detalhe: "Detalhe da citação",
  escolha: "Escolha uma citação para ver o detalhe.",
  textoOficial: "Texto oficial",
  fonte: "Ver na fonte oficial",
  erros: "Erros",
  avisos: "Avisos",
  correcao: "Correção",
  original: "Original",
  novo: "Novo",
  candidatos: "Candidatos",
  omitidas: (n: number) => `Mais ${n} dispositivos na fonte.`,
  aceitar: "Aceitar correção",
  reportarCorrecao: "Reportar correção errada",
  registrado: "Registrado. Obrigado.",
  caracteres: (n: number, limite: number) => `${n.toLocaleString("pt-BR")} de ${limite.toLocaleString("pt-BR")} caracteres`,
  status: { VIGENTE: "vigente", REVOGADO: "revogado", VETADO: "vetado" } as Record<string, string>,
};

export function formatarData(iso: string | null): string {
  if (!iso) return "—";
  const [year, month, day] = iso.split("-");
  return `${day}/${month}/${year}`;
}
