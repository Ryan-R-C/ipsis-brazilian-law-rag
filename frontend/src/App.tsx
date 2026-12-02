import { useEffect, useState } from "react";
import { obterBase, type RespostaBase } from "./api";
import { Perguntar } from "./componentes/Perguntar";
import { VerificarTexto } from "./componentes/VerificarTexto";
import { formatarData, TEXTOS } from "./textos";

type Aba = "perguntar" | "verificar";

export function App() {
  const [base, setBase] = useState<RespostaBase | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [aba, setAba] = useState<Aba>("verificar");

  useEffect(() => {
    obterBase()
      .then((b) => {
        setBase(b);
        if (b.perguntar_disponivel) setAba("perguntar");
      })
      .catch((e: Error) => setErro(e.message));
  }, []);

  const perguntarLigado = base?.perguntar_disponivel ?? false;

  return (
    <div className="pagina">
      <header className="topo">
        <h1>
          {TEXTOS.titulo} <small>{TEXTOS.lema}</small>
        </h1>
        {/* RN-603: a data da base fica sempre visível. */}
        <p className="data-base" data-testid="data-base">
          {TEXTOS.dataBase}: <strong>{formatarData(base?.data_base ?? null)}</strong>
        </p>
      </header>
      <nav className="abas" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={aba === "perguntar"}
          disabled={!perguntarLigado}
          onClick={() => setAba("perguntar")}
        >
          {TEXTOS.abaPerguntar}
          {base && !perguntarLigado && <small> ({TEXTOS.indisponivel})</small>}
        </button>
        <button type="button" role="tab" aria-selected={aba === "verificar"} onClick={() => setAba("verificar")}>
          {TEXTOS.abaVerificar}
        </button>
      </nav>
      {/* RN-706: com o teto atingido, a mensagem explica o que continua funcionando. */}
      {base?.aviso_llm && <p className="aviso-llm" role="note">{base.aviso_llm}</p>}
      <main role="tabpanel">
        {erro && <p role="alert" className="erro">{erro}</p>}
        {base && aba === "perguntar" && <Perguntar base={base} />}
        {base && aba === "verificar" && <VerificarTexto base={base} />}
      </main>
    </div>
  );
}
