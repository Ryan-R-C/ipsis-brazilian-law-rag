import { useState, type FormEvent } from "react";
import { verify, type BaseResponse, type VerifyResponse } from "../api";
import { countCharacters } from "../marks";
import { TEXTS } from "../texts";
import { Badge } from "./Badge";
import { ResultPanel } from "./ResultPanel";

// RN-505: no regeneration; the text only changes in the marked corrections. The user's text stays
// only in the page's memory, out of the history (RN-701, RN-705).
export function VerifyText({ base }: { base: BaseResponse }) {
  const [text, setText] = useState("");
  const [sentText, setSentText] = useState("");
  const [result, setResult] = useState<VerifyResponse | null>(null);
  const [round, setRound] = useState(0);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const length = countCharacters(text); // as the backend counts (RN-704)
  const tooLong = length > base.limite_caracteres;

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!text.trim() || tooLong) return;
    setChecking(true);
    setError(null);
    try {
      const r = await verify(text);
      setSentText(text);
      setResult(r);
      setRound((n) => n + 1);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setChecking(false);
    }
  };

  return (
    <div className="verify">
      <form onSubmit={submit} className="input">
        <label htmlFor="text">{TEXTS.inputLabel}</label>
        {/* RN-702 */}
        <p className="privacy-notice">{base.aviso_privacidade}</p>
        {/* RN-706: with the LLM off, extraction is by rules only. */}
        {!base.extracao_llm && <p className="llm-notice">{TEXTS.rulesOnly}</p>}
        <textarea
          id="text"
          value={text}
          placeholder={TEXTS.placeholder}
          onChange={(e) => setText(e.target.value)}
          rows={10}
        />
        <div className="input-footer">
          <span className={tooLong ? "counter exceeded" : "counter"} aria-live="polite">
            {TEXTS.characters(length, base.limite_caracteres)}
          </span>
          <button type="submit" disabled={checking || !text.trim() || tooLong}>
            {checking ? TEXTS.checking : TEXTS.verifyButton}
          </button>
        </div>
      </form>

      {checking && (
        <p role="status">
          <Badge state="CONFERINDO" />
        </p>
      )}
      {error && <p role="alert" className="error">{error}</p>}
      {result && <ResultPanel key={round} base={base} text={sentText} result={result} />}
    </div>
  );
}
