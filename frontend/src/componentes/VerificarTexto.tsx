import { useState, type FormEvent } from "react";
import { verificar, type RespostaBase, type RespostaVerificar } from "../api";
import { contarCaracteres } from "../marcas";
import { TEXTOS } from "../textos";
import { PainelResultado } from "./PainelResultado";
import { Selo } from "./Selo";

// RN-505: sem regeneração; o texto só muda nas correções marcadas. O texto do usuário fica só
// na memória da página, fora do histórico (RN-701, RN-705).
export function VerificarTexto({ base }: { base: RespostaBase }) {
  const [texto, setTexto] = useState("");
  const [enviado, setEnviado] = useState("");
  const [resultado, setResultado] = useState<RespostaVerificar | null>(null);
  const [rodada, setRodada] = useState(0);
  const [conferindo, setConferindo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const tamanho = contarCaracteres(texto); // como o backend conta (RN-704)
  const longo = tamanho > base.limite_caracteres;

  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!texto.trim() || longo) return;
    setConferindo(true);
    setErro(null);
    try {
      const r = await verificar(texto);
      setEnviado(texto);
      setResultado(r);
      setRodada((n) => n + 1);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setConferindo(false);
    }
  };

  return (
    <div className="verificar">
      <form onSubmit={enviar} className="entrada">
        <label htmlFor="texto">{TEXTOS.rotuloEntrada}</label>
        {/* RN-702 */}
        <p className="aviso-privacidade">{base.aviso_privacidade}</p>
        {/* RN-706: com o LLM desligado, a extração é só por regras. */}
        {!base.extracao_llm && <p className="aviso-llm">{TEXTOS.soRegras}</p>}
        <textarea
          id="texto"
          value={texto}
          placeholder={TEXTOS.marcador}
          onChange={(e) => setTexto(e.target.value)}
          rows={10}
        />
        <div className="entrada-rodape">
          <span className={longo ? "contador excedido" : "contador"} aria-live="polite">
            {TEXTOS.caracteres(tamanho, base.limite_caracteres)}
          </span>
          <button type="submit" disabled={conferindo || !texto.trim() || longo}>
            {conferindo ? TEXTOS.verificando : TEXTOS.botaoVerificar}
          </button>
        </div>
      </form>

      {conferindo && (
        <p role="status">
          <Selo estado="CONFERINDO" />
        </p>
      )}
      {erro && <p role="alert" className="erro">{erro}</p>}
      {resultado && <PainelResultado key={rodada} base={base} texto={enviado} resultado={resultado} />}
    </div>
  );
}
