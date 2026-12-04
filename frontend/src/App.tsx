import { useEffect, useState } from "react";
import { obterBase, type RespostaBase } from "./api";
import { Perguntar } from "./componentes/Perguntar";
import { VerificarTexto } from "./componentes/VerificarTexto";
import { formatarData, TEXTOS } from "./textos";

type Tab = "perguntar" | "verificar";

export function App() {
  const [base, setBase] = useState<RespostaBase | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("verificar");

  useEffect(() => {
    obterBase()
      .then((b) => {
        setBase(b);
        if (b.perguntar_disponivel) setTab("perguntar");
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const askEnabled = base?.perguntar_disponivel ?? false;

  return (
    <div className="pagina">
      <header className="topo">
        <h1>
          {TEXTOS.titulo} <small>{TEXTOS.lema}</small>
        </h1>
        {/* RN-603: the base date is always visible. */}
        <p className="data-base" data-testid="data-base">
          {TEXTOS.dataBase}: <strong>{formatarData(base?.data_base ?? null)}</strong>
        </p>
      </header>
      <nav className="abas" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "perguntar"}
          disabled={!askEnabled}
          onClick={() => setTab("perguntar")}
        >
          {TEXTOS.abaPerguntar}
          {base && !askEnabled && <small> ({TEXTOS.indisponivel})</small>}
        </button>
        <button type="button" role="tab" aria-selected={tab === "verificar"} onClick={() => setTab("verificar")}>
          {TEXTOS.abaVerificar}
        </button>
      </nav>
      {/* RN-706: with the cap reached, the message explains what keeps working. */}
      {base?.aviso_llm && <p className="aviso-llm" role="note">{base.aviso_llm}</p>}
      <main role="tabpanel">
        {error && <p role="alert" className="erro">{error}</p>}
        {base && tab === "perguntar" && <Perguntar base={base} />}
        {base && tab === "verificar" && <VerificarTexto base={base} />}
      </main>
    </div>
  );
}
