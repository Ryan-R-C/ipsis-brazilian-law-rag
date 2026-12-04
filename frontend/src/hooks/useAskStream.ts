import { useCallback, useReducer } from "react";
import { perguntar, type EventoPerguntar, type RespostaVerificar } from "../api";
import { TEXTOS } from "../textos";

/** One version of the answer as it streams in (RN-504: the server may regenerate it). */
export interface AnswerVersion {
  text: string;
  spans: [number, number][]; // citations still being checked (RN-606)
  result: RespostaVerificar | null;
}

/** An answer whose validation finished, ready to be shown. */
export interface FinishedAnswer {
  question: string;
  text: string;
  response: RespostaVerificar;
  version: number; // the version the server kept
  last: number; // the last version generated
  // Was the regenerated version validated? If not, the regeneration failed (RN-504).
  regeneratedValidated: boolean;
}

export interface AskState {
  versions: Record<number, AnswerVersion>;
  current: number; // the version being generated
  finished: FinishedAnswer | null;
  round: number; // remounts the result panel for each new answer
  busy: boolean;
  error: string | null;
}

export type AskAction =
  | { type: "started" }
  | { type: "versions"; versions: Record<number, AnswerVersion> }
  | { type: "regenerating"; version: number }
  | { type: "finished"; answer: FinishedAnswer }
  | { type: "shown"; answer: FinishedAnswer }
  | { type: "failed"; error: string }
  | { type: "stopped" };

export const INITIAL_ASK_STATE: AskState = {
  versions: {},
  current: 0,
  finished: null,
  round: 0,
  busy: false,
  error: null,
};

export function askReducer(state: AskState, action: AskAction): AskState {
  switch (action.type) {
    case "started":
      return { ...state, versions: {}, current: 1, finished: null, error: null, busy: true };
    case "versions":
      return { ...state, versions: action.versions };
    case "regenerating":
      return { ...state, current: action.version };
    case "finished":
      return { ...state, finished: action.answer, round: state.round + 1 };
    case "shown":
      return { ...state, finished: action.answer, round: state.round + 1, error: null };
    case "failed":
      return { ...state, error: action.error };
    case "stopped":
      return { ...state, busy: false };
  }
}

const EMPTY_VERSION: AnswerVersion = { text: "", spans: [], result: null };

/** The versions after one SSE event that changes them; `null` for events that do not. */
function updateVersions(
  versions: Record<number, AnswerVersion>,
  e: EventoPerguntar,
): Record<number, AnswerVersion> | null {
  if (e.tipo !== "texto" && e.tipo !== "conferindo" && e.tipo !== "resultado") return null;
  const previous = versions[e.versao] ?? EMPTY_VERSION;
  const next =
    e.tipo === "texto"
      ? { ...previous, text: previous.text + e.delta }
      : e.tipo === "conferindo"
        ? { ...previous, spans: e.trechos }
        : { ...previous, text: e.texto, result: e.resposta };
  return { ...versions, [e.versao]: next };
}

/**
 * Perguntar mode stream. RN-606: text streams in and citations show as "Conferindo…" until the
 * result arrives; the answer only counts as finished after validation and any regeneration
 * (RN-504). `onFinished` runs once per finished answer (the caller stores it in the history).
 */
export function useAskStream(onFinished: (answer: FinishedAnswer) => void) {
  const [state, dispatch] = useReducer(askReducer, INITIAL_ASK_STATE);

  const ask = useCallback(
    async (question: string) => {
      dispatch({ type: "started" });
      // The handler reads the versions synchronously on "final", so it keeps its own copy.
      let versions: Record<number, AnswerVersion> = {};
      let last = 1;
      let ended = false;
      const onEvent = (e: EventoPerguntar) => {
        const updated = updateVersions(versions, e);
        if (updated) {
          versions = updated;
          dispatch({ type: "versions", versions });
          return;
        }
        switch (e.tipo) {
          case "regenerando":
            last = e.versao;
            dispatch({ type: "regenerating", version: e.versao });
            break;
          case "final": {
            ended = true;
            const v = versions[e.versao];
            if (v?.result) {
              const answer: FinishedAnswer = {
                question,
                text: v.text,
                response: v.result,
                version: e.versao,
                last,
                regeneratedValidated: !!versions[last]?.result,
              };
              dispatch({ type: "finished", answer });
              onFinished(answer);
            }
            break;
          }
          case "erro":
            ended = true;
            dispatch({ type: "failed", error: e.detalhe });
            break;
        }
      };
      try {
        await perguntar(question, onEvent);
        // The stream ended with neither "final" nor "erro" (connection cut): nothing was checked.
        if (!ended) dispatch({ type: "failed", error: TEXTOS.fluxoInterrompido });
      } catch (e) {
        dispatch({ type: "failed", error: (e as Error).message });
      } finally {
        dispatch({ type: "stopped" });
      }
    },
    [onFinished],
  );

  /** Shows an answer from the history, as a finished answer with no regeneration. */
  const show = useCallback((answer: FinishedAnswer) => {
    dispatch({ type: "shown", answer });
  }, []);

  return { state, ask, show };
}
