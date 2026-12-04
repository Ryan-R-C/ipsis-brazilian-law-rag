import { useCallback, useReducer, type FormEvent } from "react";
import type { RespostaBase } from "../api";
import { apagarHistorico, guardarNoHistorico, lerHistorico, type ItemHistorico } from "../historico";
import { useAskStream, type FinishedAnswer } from "../hooks/useAskStream";
import { contarCaracteres } from "../marcas";
import { TEXTOS } from "../textos";
import { PainelResultado } from "./PainelResultado";
import { Selo } from "./Selo";
import { TextoConferindo } from "./TextoConferindo";

// The form and the browser history (RN-705); the stream itself lives in `useAskStream`.
interface FormState {
  question: string;
  history: ItemHistorico[];
  historyCleared: boolean;
}

type FormAction =
  | { type: "typed"; question: string }
  | { type: "submitted" }
  | { type: "historySaved"; history: ItemHistorico[] }
  | { type: "historyCleared" };

function formReducer(state: FormState, action: FormAction): FormState {
  switch (action.type) {
    case "typed":
      return { ...state, question: action.question };
    case "submitted":
      return { ...state, historyCleared: false };
    case "historySaved":
      return { ...state, history: action.history };
    case "historyCleared":
      return { ...state, history: [], historyCleared: true };
  }
}

const initialForm = (): FormState => ({ question: "", history: lerHistorico(), historyCleared: false });

// Perguntar mode. RN-606: streamed text, citations as "Conferindo…" until the result, and the
// answer only counts as finished after validation and any regeneration (RN-504).
export function Perguntar({ base }: { base: RespostaBase }) {
  const [form, dispatchForm] = useReducer(formReducer, undefined, initialForm);
  const saveToHistory = useCallback((answer: FinishedAnswer) => {
    const history = guardarNoHistorico({
      data: new Date().toISOString(),
      pergunta: answer.question,
      texto: answer.text,
      resposta: answer.response,
    });
    dispatchForm({ type: "historySaved", history });
  }, []);
  const { state, ask, show } = useAskStream(saveToHistory);
  const { question, history, historyCleared } = form;
  const { finished, busy, error } = state;
  const length = contarCaracteres(question);
  const tooLong = length > base.limite_caracteres;

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!question.trim() || tooLong || busy) return;
    dispatchForm({ type: "submitted" });
    await ask(question);
  };

  const open = (item: ItemHistorico) => {
    dispatchForm({ type: "typed", question: item.pergunta });
    show({
      question: item.pergunta,
      text: item.texto,
      response: item.resposta,
      version: 1,
      last: 1,
      regeneratedValidated: false,
    });
  };

  const clearHistory = () => {
    apagarHistorico();
    dispatchForm({ type: "historyCleared" });
  };

  const inProgress = !finished && busy ? state.versions[state.current] : undefined;

  return (
    <div className="perguntar">
      <form onSubmit={submit} className="entrada">
        <label htmlFor="pergunta">{TEXTOS.rotuloPergunta}</label>
        {/* RN-702 */}
        <p className="aviso-privacidade">{base.aviso_privacidade}</p>
        <textarea
          id="pergunta"
          value={question}
          placeholder={TEXTOS.marcadorPergunta}
          onChange={(e) => dispatchForm({ type: "typed", question: e.target.value })}
          rows={3}
        />
        <div className="entrada-rodape">
          <span className={tooLong ? "contador excedido" : "contador"} aria-live="polite">
            {TEXTOS.caracteres(length, base.limite_caracteres)}
          </span>
          <button type="submit" disabled={busy || !question.trim() || tooLong}>
            {busy ? TEXTOS.gerando : TEXTOS.botaoPerguntar}
          </button>
        </div>
      </form>

      {error && <p role="alert" className="erro">{error}</p>}

      {busy && !finished && (
        <section className="em-curso" aria-live="polite">
          <p role="status">
            <Selo estado="CONFERINDO" /> {state.current > 1 ? TEXTOS.regenerando : TEXTOS.gerando}
          </p>
          {inProgress && <TextoConferindo text={inProgress.text} spans={inProgress.spans} />}
        </section>
      )}

      {finished && (
        <>
          <h2>{TEXTOS.respostaGerada}</h2>
          {finished.last > 1 && (
            <p className="aviso-versao" role="note">
              {!finished.regeneratedValidated
                ? TEXTOS.regeneracaoFalhou(finished.version)
                : finished.version < finished.last
                  ? TEXTOS.ficouAnterior(finished.version)
                  : TEXTOS.versaoRegenerada}
            </p>
          )}
          <PainelResultado key={state.round} base={base} text={finished.text} result={finished.response} />
        </>
      )}

      <section className="historico" aria-label={TEXTOS.historico}>
        <h2>{TEXTOS.historico}</h2>
        {historyCleared && <p role="status">{TEXTOS.historicoApagado}</p>}
        {history.length === 0 ? (
          <p>{TEXTOS.semHistorico}</p>
        ) : (
          <>
            <ol>
              {history.map((item, i) => (
                <li key={`${item.data}-${i}`}>
                  <button type="button" onClick={() => open(item)}>
                    {item.pergunta}
                  </button>{" "}
                  <small>{new Date(item.data).toLocaleString("pt-BR")}</small>
                </li>
              ))}
            </ol>
            <button type="button" onClick={clearHistory}>
              {TEXTOS.apagarHistorico}
            </button>
          </>
        )}
      </section>
    </div>
  );
}
