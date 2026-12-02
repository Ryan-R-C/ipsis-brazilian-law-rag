import { useState, type FormEvent } from "react";
import { verificar, type RespostaBase, type RespostaVerificar } from "../api";
import { contarCaracteres } from "../marcas";
import { TEXTOS } from "../textos";
import { Detalhe } from "./Detalhe";
import { Resumo } from "./Resumo";
import { Selo } from "./Selo";
import { TextoMarcado } from "./TextoMarcado";

// RN-505: sem regeneração; o texto só muda nas correções marcadas. O texto do usuário fica só
// na memória da página (RN-701, RN-705).
export function VerificarTexto({ base }: { base: RespostaBase }) {
  const [texto, setTexto] = useState("");
  const [enviado, setEnviado] = useState("");
  const [resultado, setResultado] = useState<RespostaVerificar | null>(null);
  const [selecionada, setSelecionada] = useState<number | null>(null);
  const [conferindo, setConferindo] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [copiado, setCopiado] = useState(false);
  const tamanho = contarCaracteres(texto); // como o backend conta (RN-704)
  const longo = tamanho > base.limite_caracteres;

  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!texto.trim() || longo) return;
    setConferindo(true);
    setErro(null);
    setCopiado(false);
    try {
      const r = await verificar(texto);
      setEnviado(texto);
      setResultado(r);
      setSelecionada(r.citacoes.findIndex((c) => c.estado !== "REFERENCIA_GENERICA"));
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setConferindo(false);
    }
  };

  const copiar = async () => {
    if (!resultado) return;
    await navigator.clipboard.writeText(resultado.texto_corrigido);
    setCopiado(true);
  };

  const c = resultado && selecionada !== null && selecionada >= 0 ? resultado.citacoes[selecionada] : null;
  const temCorrecao = resultado?.citacoes.some((x) => x.correcao) ?? false;

  return (
    <div className="verificar">
      <form onSubmit={enviar} className="entrada">
        <label htmlFor="texto">{TEXTOS.rotuloEntrada}</label>
        {/* RN-702 */}
        <p className="aviso-privacidade">{base.aviso_privacidade}</p>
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

      {resultado && (
        <section className="resultado">
          <Resumo resumo={resultado.resumo} />
          {/* RN-604 */}
          <p className="aviso-resultados">{base.aviso_resultados}</p>
          {resultado.citacoes.length === 0 ? (
            <p>{TEXTOS.semCitacoes}</p>
          ) : (
            <div className="colunas">
              <div>
                <TextoMarcado
                  texto={enviado}
                  citacoes={resultado.citacoes}
                  selecionada={selecionada}
                  aoSelecionar={setSelecionada}
                />
                {temCorrecao && (
                  <p>
                    <button type="button" onClick={copiar}>
                      {TEXTOS.copiar}
                    </button>{" "}
                    {copiado && <span role="status">{TEXTOS.copiado}</span>}
                  </p>
                )}
                <h2>{TEXTOS.listaCitacoes}</h2>
                <ol className="lista-citacoes" aria-label={TEXTOS.listaCitacoes}>
                  {resultado.citacoes.map((x, i) => (
                    <li key={i}>
                      <button type="button" onClick={() => setSelecionada(i)} aria-pressed={i === selecionada}>
                        <Selo estado={x.estado} /> {x.trecho}
                      </button>
                    </li>
                  ))}
                </ol>
              </div>
              <aside>{c ? <Detalhe c={c} dataBase={resultado.data_base} /> : <p>{TEXTOS.escolha}</p>}</aside>
            </div>
          )}
        </section>
      )}
    </div>
  );
}
