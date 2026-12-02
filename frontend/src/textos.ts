// Textos da interface que não vêm da API. RN-605: sem "garantido", "100%",
// "validado juridicamente" ou "sem erros".
export const TEXTOS = {
  titulo: "Ipsis",
  lema: "toda citação, ipsis litteris",
  abaPerguntar: "Perguntar",
  abaVerificar: "Verificar texto",
  emBreve: "em breve",
  rotuloEntrada: "Texto para verificar",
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
  const [a, m, d] = iso.split("-");
  return `${d}/${m}/${a}`;
}
