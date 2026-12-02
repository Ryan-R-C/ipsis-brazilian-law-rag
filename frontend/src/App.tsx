import { useEffect, useState } from "react";
import { obterBase, type RespostaBase } from "./api";
import { VerificarTexto } from "./componentes/VerificarTexto";
import { formatarData, TEXTOS } from "./textos";

export function App() {
  const [base, setBase] = useState<RespostaBase | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    obterBase()
      .then(setBase)
      .catch((e: Error) => setErro(e.message));
  }, []);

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
        <button type="button" role="tab" aria-selected="false" disabled>
          {TEXTOS.abaPerguntar} <small>({TEXTOS.emBreve})</small>
        </button>
        <button type="button" role="tab" aria-selected="true">
          {TEXTOS.abaVerificar}
        </button>
      </nav>
      <main role="tabpanel">
        {erro && <p role="alert" className="erro">{erro}</p>}
        {base && <VerificarTexto base={base} />}
      </main>
    </div>
  );
}
