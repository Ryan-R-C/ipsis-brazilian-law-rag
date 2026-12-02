// Formato da API (backend/src/ipsis/api/esquemas.py).

export type Estado =
  | "CONFERIDA"
  | "CORRIGIDA"
  | "DIVERGENTE"
  | "FORA_DA_BASE"
  | "REFERENCIA_GENERICA";

export interface Diploma {
  id: string;
  nome: string;
  url: string;
  data_coleta: string;
}

export interface RespostaBase {
  data_base: string | null;
  diplomas: Diploma[];
  estados: { estado: Estado; rotulo: string }[];
  aviso_resultados: string;
  aviso_privacidade: string;
  limite_caracteres: number;
  perguntar_disponivel: boolean; // RN-706
  extracao_llm: boolean; // RN-706
  aviso_llm: string | null; // RN-706
}

export interface Linha {
  id: string;
  rotulo: string;
  texto: string;
  nivel: number;
}

export interface DispositivoDetalhe {
  id: string;
  escrito: string;
  diploma: string;
  status: "VIGENTE" | "REVOGADO" | "VETADO";
  url_fonte: string;
  linhas: Linha[];
  linhas_omitidas: number;
}

export interface Nomeado {
  codigo: string;
  nome: string;
}

export interface Correcao {
  original: string;
  novo: string;
  motivo: string;
  dispositivo_id: string;
  inicio: number;
  fim: number;
}

export interface Citacao {
  inicio: number;
  fim: number;
  trecho: string;
  metodo_extracao: "REGRA" | "LLM";
  estado: Estado;
  rotulo: string;
  erros: Nomeado[];
  avisos: Nomeado[];
  explicacao: string;
  dispositivo: DispositivoDetalhe | null;
  correcao: Correcao | null;
  candidatos: DispositivoDetalhe[];
}

export interface RespostaVerificar {
  data_base: string | null;
  resumo: Record<Estado, number>;
  citacoes: Citacao[];
  texto_corrigido: string;
}

export class ErroApi extends Error {}

async function ler<T>(resposta: Response): Promise<T> {
  if (!resposta.ok) {
    let detalhe = "Não foi possível falar com o servidor.";
    try {
      const corpo = (await resposta.json()) as { detalhe?: string };
      if (corpo.detalhe) detalhe = corpo.detalhe;
    } catch {
      // corpo sem JSON: fica a mensagem padrão
    }
    throw new ErroApi(detalhe);
  }
  return (await resposta.json()) as T;
}

export async function obterBase(): Promise<RespostaBase> {
  return ler(await fetch("/api/base"));
}

export async function verificar(texto: string): Promise<RespostaVerificar> {
  return ler(
    await fetch("/api/verificar", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ texto }),
    }),
  );
}

// --- Modo Perguntar (RN-504, RN-606): eventos em SSE --------------------------------------------

export type EventoPerguntar =
  | { tipo: "texto"; versao: number; delta: string }
  | { tipo: "conferindo"; versao: number; trechos: [number, number][] }
  | { tipo: "resultado"; versao: number; texto: string; resposta: RespostaVerificar }
  | { tipo: "regenerando"; versao: number }
  | { tipo: "final"; versao: number }
  | { tipo: "erro"; detalhe: string };

/** Separa os eventos completos de um trecho de SSE; devolve também o que sobrou (incompleto). */
export function lerSse(buffer: string): [EventoPerguntar[], string] {
  const eventos: EventoPerguntar[] = [];
  const blocos = buffer.split("\n\n");
  const resto = blocos.pop() ?? "";
  for (const bloco of blocos) {
    let tipo = "";
    let dados = "";
    for (const linha of bloco.split("\n")) {
      if (linha.startsWith("event: ")) tipo = linha.slice(7);
      else if (linha.startsWith("data: ")) dados += linha.slice(6);
    }
    if (tipo && dados) eventos.push({ tipo, ...JSON.parse(dados) } as EventoPerguntar);
  }
  return [eventos, resto];
}

export async function perguntar(
  pergunta: string,
  aoEvento: (e: EventoPerguntar) => void,
  sinal?: AbortSignal,
): Promise<void> {
  const resposta = await fetch("/api/perguntar", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ pergunta }),
    signal: sinal,
  });
  if (!resposta.ok || !resposta.body) {
    await ler(resposta);
    throw new ErroApi("Não foi possível falar com o servidor.");
  }
  const leitor = resposta.body.getReader();
  const decodificador = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await leitor.read();
    if (done) break;
    const [eventos, resto] = lerSse(buffer + decodificador.decode(value, { stream: true }));
    buffer = resto;
    eventos.forEach(aoEvento);
  }
  const [eventos] = lerSse(buffer + "\n\n");
  eventos.forEach(aoEvento);
}

export type Acao = "ACEITAR" | "REPORTAR";

// RN-703: só dispositivo, estado, erros e ação; nenhum texto.
export async function reportar(c: Citacao, acao: Acao): Promise<void> {
  if (!c.correcao) return;
  const resposta = await fetch("/api/reportes", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      dispositivo_id: c.correcao.dispositivo_id,
      estado: c.estado,
      erros: c.erros.map((e) => e.codigo),
      acao,
    }),
  });
  if (!resposta.ok) throw new ErroApi("Não foi possível registrar.");
}
