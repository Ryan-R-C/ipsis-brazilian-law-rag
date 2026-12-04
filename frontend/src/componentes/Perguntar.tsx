import { useRef, useState, type FormEvent } from "react";
import { perguntar, type EventoPerguntar, type RespostaBase, type RespostaVerificar } from "../api";
import { apagarHistorico, guardarNoHistorico, lerHistorico, type ItemHistorico } from "../historico";
import { contarCaracteres } from "../marcas";
import { TEXTOS } from "../textos";
import { PainelResultado } from "./PainelResultado";
import { Selo } from "./Selo";
import { TextoConferindo } from "./TextoConferindo";

interface Versao {
  texto: string;
  trechos: [number, number][];
  resultado: RespostaVerificar | null;
}

interface Concluida {
  pergunta: string;
  texto: string;
  resposta: RespostaVerificar;
  versao: number;
  ultima: number;
  // A versão regenerada chegou a ser validada? Se não, a regeneração falhou (RN-504).
  regeneradaValidada: boolean;
}

// Modo Perguntar. RN-606: texto em streaming, citações como "Conferindo…" até o resultado, e a
// resposta só é dada como concluída depois da validação e da eventual regeneração (RN-504).
export function Perguntar({ base }: { base: RespostaBase }) {
  const [pergunta, setPergunta] = useState("");
  const [versoes, setVersoes] = useState<Record<number, Versao>>({});
  const [atual, setAtual] = useState(0);
  const [concluida, setConcluida] = useState<Concluida | null>(null);
  const [rodada, setRodada] = useState(0);
  const [ocupado, setOcupado] = useState(false);
  const [erro, setErro] = useState<string | null>(null);
  const [historico, setHistorico] = useState<ItemHistorico[]>(() => lerHistorico());
  const [apagado, setApagado] = useState(false);
  const versoesRef = useRef<Record<number, Versao>>({});
  const tamanho = contarCaracteres(pergunta);
  const longa = tamanho > base.limite_caracteres;

  const mudar = (versao: number, f: (v: Versao) => Versao) => {
    const anterior = versoesRef.current[versao] ?? { texto: "", trechos: [], resultado: null };
    versoesRef.current = { ...versoesRef.current, [versao]: f(anterior) };
    setVersoes(versoesRef.current);
  };

  const enviar = async (ev: FormEvent) => {
    ev.preventDefault();
    if (!pergunta.trim() || longa || ocupado) return;
    const feita = pergunta;
    versoesRef.current = {};
    setVersoes({});
    setAtual(1);
    setConcluida(null);
    setErro(null);
    setApagado(false);
    setOcupado(true);
    let ultima = 1;
    let terminou = false;
    const aoEvento = (e: EventoPerguntar) => {
      switch (e.tipo) {
        case "texto":
          mudar(e.versao, (v) => ({ ...v, texto: v.texto + e.delta }));
          break;
        case "conferindo":
          mudar(e.versao, (v) => ({ ...v, trechos: e.trechos }));
          break;
        case "resultado":
          mudar(e.versao, (v) => ({ ...v, texto: e.texto, resultado: e.resposta }));
          break;
        case "regenerando":
          ultima = e.versao;
          setAtual(e.versao);
          break;
        case "final": {
          terminou = true;
          const v = versoesRef.current[e.versao];
          if (v?.resultado) {
            const regeneradaValidada = !!versoesRef.current[ultima]?.resultado;
            const fim = { pergunta: feita, texto: v.texto, resposta: v.resultado, versao: e.versao, ultima, regeneradaValidada };
            setConcluida(fim);
            setRodada((n) => n + 1);
            setHistorico(
              guardarNoHistorico({ data: new Date().toISOString(), pergunta: feita, texto: v.texto, resposta: v.resultado }),
            );
          }
          break;
        }
        case "erro":
          terminou = true;
          setErro(e.detalhe);
          break;
      }
    };
    try {
      await perguntar(feita, aoEvento);
      // O fluxo acabou sem "final" nem "erro" (conexão cortada): a resposta não foi conferida.
      if (!terminou) setErro(TEXTOS.fluxoInterrompido);
    } catch (e) {
      setErro((e as Error).message);
    } finally {
      setOcupado(false);
    }
  };

  const abrir = (item: ItemHistorico) => {
    setPergunta(item.pergunta);
    setConcluida({ pergunta: item.pergunta, texto: item.texto, resposta: item.resposta, versao: 1, ultima: 1, regeneradaValidada: false });
    setRodada((n) => n + 1);
    setErro(null);
  };

  const apagar = () => {
    apagarHistorico();
    setHistorico([]);
    setApagado(true);
  };

  const emCurso = !concluida && ocupado ? versoes[atual] : undefined;

  return (
    <div className="perguntar">
      <form onSubmit={enviar} className="entrada">
        <label htmlFor="pergunta">{TEXTOS.rotuloPergunta}</label>
        {/* RN-702 */}
        <p className="aviso-privacidade">{base.aviso_privacidade}</p>
        <textarea
          id="pergunta"
          value={pergunta}
          placeholder={TEXTOS.marcadorPergunta}
          onChange={(e) => setPergunta(e.target.value)}
          rows={3}
        />
        <div className="entrada-rodape">
          <span className={longa ? "contador excedido" : "contador"} aria-live="polite">
            {TEXTOS.caracteres(tamanho, base.limite_caracteres)}
          </span>
          <button type="submit" disabled={ocupado || !pergunta.trim() || longa}>
            {ocupado ? TEXTOS.gerando : TEXTOS.botaoPerguntar}
          </button>
        </div>
      </form>

      {erro && <p role="alert" className="erro">{erro}</p>}

      {ocupado && !concluida && (
        <section className="em-curso" aria-live="polite">
          <p role="status">
            <Selo estado="CONFERINDO" /> {atual > 1 ? TEXTOS.regenerando : TEXTOS.gerando}
          </p>
          {emCurso && <TextoConferindo texto={emCurso.texto} trechos={emCurso.trechos} />}
        </section>
      )}

      {concluida && (
        <>
          <h2>{TEXTOS.respostaGerada}</h2>
          {concluida.ultima > 1 && (
            <p className="aviso-versao" role="note">
              {!concluida.regeneradaValidada
                ? TEXTOS.regeneracaoFalhou(concluida.versao)
                : concluida.versao < concluida.ultima
                  ? TEXTOS.ficouAnterior(concluida.versao)
                  : TEXTOS.versaoRegenerada}
            </p>
          )}
          <PainelResultado key={rodada} base={base} texto={concluida.texto} resultado={concluida.resposta} />
        </>
      )}

      <section className="historico" aria-label={TEXTOS.historico}>
        <h2>{TEXTOS.historico}</h2>
        {apagado && <p role="status">{TEXTOS.historicoApagado}</p>}
        {historico.length === 0 ? (
          <p>{TEXTOS.semHistorico}</p>
        ) : (
          <>
            <ol>
              {historico.map((item, i) => (
                <li key={`${item.data}-${i}`}>
                  <button type="button" onClick={() => abrir(item)}>
                    {item.pergunta}
                  </button>{" "}
                  <small>{new Date(item.data).toLocaleString("pt-BR")}</small>
                </li>
              ))}
            </ol>
            <button type="button" onClick={apagar}>
              {TEXTOS.apagarHistorico}
            </button>
          </>
        )}
      </section>
    </div>
  );
}
