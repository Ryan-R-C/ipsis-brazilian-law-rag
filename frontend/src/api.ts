// API client. The JSON shapes come from `api.gen.ts`, generated from the backend's OpenAPI
// schema (backend/src/ipsis/api/schemas.py) by `npm run gen:api`; this module re-exports them
// under the names the components use. JSON fields stay in Portuguese: they are the API contract.
import type { components } from "./api.gen";

type Schemas = components["schemas"];

export type Estado = Schemas["CitationState"];
export type Diploma = Schemas["StatuteInfo"];
export type RespostaBase = Schemas["BaseResponse"];
export type Linha = Schemas["DetailLine"];
export type DispositivoDetalhe = Schemas["ProvisionDetail"];
export type Nomeado = Schemas["Named"];
export type Correcao = Schemas["CorrectionOut"];
export type Citacao = Schemas["CitationOut"];
export type Acao = Schemas["Action"];

// openapi-typescript drops the schema's `propertyNames` (the keys are `CitationState`), so the
// summary comes out as `{ [key: string]: number }`; the keys are narrowed back here. `Partial`
// because the schema does not promise every state as a key (`Resumo` reads it with `?? 0`).
export type RespostaVerificar = Omit<Schemas["VerifyResponse"], "resumo"> & {
  resumo: Partial<Record<Estado, number>>;
};

export class ErroApi extends Error {}

const DEFAULT_ERROR = "Não foi possível falar com o servidor.";

async function readJson<T>(response: Response): Promise<T> {
  if (!response.ok) {
    let detail = DEFAULT_ERROR;
    try {
      const body = (await response.json()) as { detalhe?: string };
      if (body.detalhe) detail = body.detalhe;
    } catch {
      // body without JSON: keep the default message
    }
    throw new ErroApi(detail);
  }
  return (await response.json()) as T;
}

export async function obterBase(): Promise<RespostaBase> {
  return readJson(await fetch("/api/base"));
}

export async function verificar(texto: string): Promise<RespostaVerificar> {
  return readJson(
    await fetch("/api/verificar", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ texto }),
    }),
  );
}

// --- Perguntar mode (RN-504, RN-606): SSE events ------------------------------------------------
// The stream is not described by the OpenAPI schema (`/api/perguntar` answers `text/event-stream`),
// so its events are typed by hand here.

export type EventoPerguntar =
  | { tipo: "texto"; versao: number; delta: string }
  | { tipo: "conferindo"; versao: number; trechos: [number, number][] }
  | { tipo: "resultado"; versao: number; texto: string; resposta: RespostaVerificar }
  | { tipo: "regenerando"; versao: number }
  | { tipo: "final"; versao: number }
  | { tipo: "erro"; detalhe: string };

/** Splits the complete events out of an SSE chunk; also returns the (incomplete) remainder. */
export function lerSse(buffer: string): [EventoPerguntar[], string] {
  const events: EventoPerguntar[] = [];
  const blocks = buffer.split("\n\n");
  const rest = blocks.pop() ?? "";
  for (const block of blocks) {
    let type = "";
    let data = "";
    for (const line of block.split("\n")) {
      if (line.startsWith("event: ")) type = line.slice(7);
      else if (line.startsWith("data: ")) data += line.slice(6);
    }
    if (type && data) events.push({ tipo: type, ...JSON.parse(data) } as EventoPerguntar);
  }
  return [events, rest];
}

export async function perguntar(
  pergunta: string,
  onEvent: (e: EventoPerguntar) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch("/api/perguntar", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ pergunta }),
    signal,
  });
  if (!response.ok || !response.body) {
    await readJson(response);
    throw new ErroApi(DEFAULT_ERROR);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    const [events, rest] = lerSse(buffer + decoder.decode(value, { stream: true }));
    buffer = rest;
    events.forEach(onEvent);
  }
  const [events] = lerSse(buffer + "\n\n");
  events.forEach(onEvent);
}

// RN-703: only the provision, the state, the errors and the action; no text.
export async function reportar(c: Citacao, acao: Acao): Promise<void> {
  if (!c.correcao) return;
  const response = await fetch("/api/reportes", {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({
      dispositivo_id: c.correcao.dispositivo_id,
      estado: c.estado,
      erros: c.erros.map((e) => e.codigo),
      acao,
    }),
  });
  if (!response.ok) throw new ErroApi("Não foi possível registrar.");
}
