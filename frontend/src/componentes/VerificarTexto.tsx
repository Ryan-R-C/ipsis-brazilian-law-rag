import { useState, type FormEvent } from "react";
import { verificar, type RespostaBase, type RespostaVerificar } from "../api";
import { contarCaracteres } from "../marcas";
import { TEXTOS } from "../textos";
import { PainelResultado } from "./PainelResultado";
import { Selo } from "./Selo";

// RN-505: no regeneration; the text only changes in the marked corrections. The user's text stays
// only in the page's memory, out of the history (RN-701, RN-705).
export function VerificarTexto({ base }: { base: RespostaBase }) {
  const [text, setText] = useState("");
  const [sentText, setSentText] = useState("");
  const [result, setResult] = useState<RespostaVerificar | null>(null);
  const [round, setRound] = useState(0);
  const [checking, setChecking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const length = contarCaracteres(text); // as the backend counts (RN-704)
  const tooLong = length > base.limite_caracteres;

  const submit = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!text.trim() || tooLong) return;
    setChecking(true);
    setError(null);
    try {
      const r = await verificar(text);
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
    <div className="verificar">
      <form onSubmit={submit} className="entrada">
        <label htmlFor="texto">{TEXTOS.rotuloEntrada}</label>
        {/* RN-702 */}
        <p className="aviso-privacidade">{base.aviso_privacidade}</p>
        {/* RN-706: with the LLM off, extraction is by rules only. */}
        {!base.extracao_llm && <p className="aviso-llm">{TEXTOS.soRegras}</p>}
        <textarea
          id="texto"
          value={text}
          placeholder={TEXTOS.marcador}
          onChange={(e) => setText(e.target.value)}
          rows={10}
        />
        <div className="entrada-rodape">
          <span className={tooLong ? "contador excedido" : "contador"} aria-live="polite">
            {TEXTOS.caracteres(length, base.limite_caracteres)}
          </span>
          <button type="submit" disabled={checking || !text.trim() || tooLong}>
            {checking ? TEXTOS.verificando : TEXTOS.botaoVerificar}
          </button>
        </div>
      </form>

      {checking && (
        <p role="status">
          <Selo estado="CONFERINDO" />
        </p>
      )}
      {error && <p role="alert" className="erro">{error}</p>}
      {result && <PainelResultado key={round} base={base} text={sentText} result={result} />}
    </div>
  );
}
