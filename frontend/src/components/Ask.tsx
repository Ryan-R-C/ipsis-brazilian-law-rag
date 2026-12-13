import { useCallback, useReducer, type FormEvent } from "react";
import type { BaseResponse } from "../api";
import { clearHistory, readHistory, saveToHistory, type HistoryItem } from "../history";
import { useAskStream, type FinishedAnswer } from "../hooks/useAskStream";
import { countCharacters } from "../marks";
import { TEXTS } from "../texts";
import { Badge } from "./Badge";
import { CheckingText } from "./CheckingText";
import { ResultPanel } from "./ResultPanel";

// The form and the browser history (RN-705); the stream itself lives in `useAskStream`.
interface FormState {
  question: string;
  history: HistoryItem[];
  historyCleared: boolean;
}

type FormAction =
  | { type: "typed"; question: string }
  | { type: "submitted" }
  | { type: "historySaved"; history: HistoryItem[] }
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

const initialForm = (): FormState => ({ question: "", history: readHistory(), historyCleared: false });

// Ask mode. RN-606: streamed text, citations as "Conferindo…" until the result, and the answer
// only counts as finished after validation and any regeneration (RN-504).
export function Ask({ base }: { base: BaseResponse }) {
  const [form, dispatchForm] = useReducer(formReducer, undefined, initialForm);
  const onFinished = useCallback((answer: FinishedAnswer) => {
    const history = saveToHistory({
      date: new Date().toISOString(),
      question: answer.question,
      text: answer.text,
      response: answer.response,
    });
    dispatchForm({ type: "historySaved", history });
  }, []);
  const { state, ask, show } = useAskStream(onFinished);
  const { question, history, historyCleared } = form;
  const { finished, busy, error } = state;
  const length = countCharacters(question);
  const tooLong = length > base.limite_caracteres;

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!question.trim() || tooLong || busy) return;
    dispatchForm({ type: "submitted" });
    await ask(question);
  };

  const open = (item: HistoryItem) => {
    dispatchForm({ type: "typed", question: item.question });
    show({
      question: item.question,
      text: item.text,
      response: item.response,
      version: 1,
      last: 1,
      regeneratedValidated: false,
    });
  };

  const onClear = () => {
    clearHistory();
    dispatchForm({ type: "historyCleared" });
  };

  const inProgress = !finished && busy ? state.versions[state.current] : undefined;

  return (
    <div className="ask">
      <form onSubmit={submit} className="input">
        <label htmlFor="question">{TEXTS.questionLabel}</label>
        {/* RN-702 */}
        <p className="privacy-notice">{base.aviso_privacidade}</p>
        <textarea
          id="question"
          value={question}
          placeholder={TEXTS.questionPlaceholder}
          onChange={(e) => dispatchForm({ type: "typed", question: e.target.value })}
          rows={3}
        />
        <div className="input-footer">
          <span className={tooLong ? "counter exceeded" : "counter"} aria-live="polite">
            {TEXTS.characters(length, base.limite_caracteres)}
          </span>
          <button type="submit" disabled={busy || !question.trim() || tooLong}>
            {busy ? TEXTS.generating : TEXTS.askButton}
          </button>
        </div>
      </form>

      {error && <p role="alert" className="error">{error}</p>}

      {busy && !finished && (
        <section className="in-progress" aria-live="polite">
          <p role="status">
            <Badge state="CONFERINDO" /> {state.current > 1 ? TEXTS.regenerating : TEXTS.generating}
          </p>
          {inProgress && <CheckingText text={inProgress.text} spans={inProgress.spans} />}
        </section>
      )}

      {finished && (
        <>
          <h2>{TEXTS.answer}</h2>
          {finished.last > 1 && (
            <p className="version-notice" role="note">
              {!finished.regeneratedValidated
                ? TEXTS.regenerationFailed(finished.version)
                : finished.version < finished.last
                  ? TEXTS.keptEarlier(finished.version)
                  : TEXTS.regeneratedVersion}
            </p>
          )}
          <ResultPanel key={state.round} base={base} text={finished.text} result={finished.response} />
        </>
      )}

      <section className="history" aria-label={TEXTS.history}>
        <h2>{TEXTS.history}</h2>
        {historyCleared && <p role="status">{TEXTS.historyCleared}</p>}
        {history.length === 0 ? (
          <p>{TEXTS.noHistory}</p>
        ) : (
          <>
            <ol>
              {history.map((item, i) => (
                <li key={`${item.date}-${i}`}>
                  <button type="button" onClick={() => open(item)}>
                    {item.question}
                  </button>{" "}
                  <small>{new Date(item.date).toLocaleString("pt-BR")}</small>
                </li>
              ))}
            </ol>
            <button type="button" onClick={onClear}>
              {TEXTS.clearHistory}
            </button>
          </>
        )}
      </section>
    </div>
  );
}
