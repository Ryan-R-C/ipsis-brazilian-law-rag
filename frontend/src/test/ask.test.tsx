import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { lerSse, type RespostaVerificar } from "../api";
import { TEXTOS } from "../texts";
import { BASE, RESULTADO } from "./fixtures";

// Respostas sintéticas (sem texto de lei, RN-806).
const V1 = "Pelo art. 9 do XX, vale a regra.";
const V2 = "Pelo art. 1 do XX, vale a regra.";
const BASE_LIGADA = { ...BASE, perguntar_disponivel: true, extracao_llm: true, aviso_llm: null };

const so = (texto: string, estado: "CONFERIDA" | "DIVERGENTE"): RespostaVerificar => {
  const trecho = texto.slice(5, 16);
  const c = { ...RESULTADO.citacoes[0], inicio: 5, fim: 16, trecho, estado, correcao: null, candidatos: [] };
  const resumo = { ...RESULTADO.resumo, CONFERIDA: 0, CORRIGIDA: 0, DIVERGENTE: 0, FORA_DA_BASE: 0, REFERENCIA_GENERICA: 0 };
  resumo[estado] = 1;
  return { data_base: "2026-11-30", resumo, citacoes: [c], texto_corrigido: texto };
};

const sse = (tipo: string, dados: object) => `event: ${tipo}\ndata: ${JSON.stringify(dados)}\n\n`;

let partes: string[];
let liberar: () => void;
let pausa: Promise<void>;

function fluxo(): Response {
  const cod = new TextEncoder();
  const corpo = new ReadableStream<Uint8Array>({
    async start(ctrl) {
      for (const [i, p] of partes.entries()) {
        if (i === 2) await pausa; // o teste olha a tela no meio do streaming
        ctrl.enqueue(cod.encode(p));
      }
      ctrl.close();
    },
  });
  return new Response(corpo, { status: 200, headers: { "content-type": "text/event-stream" } });
}

beforeEach(() => {
  localStorage.clear();
  pausa = new Promise((r) => (liberar = r));
  partes = [
    sse("texto", { versao: 1, delta: V1.slice(0, 10) }),
    sse("conferindo", { versao: 1, trechos: [[5, 16]] }),
    sse("texto", { versao: 1, delta: V1.slice(10) }),
    sse("resultado", { versao: 1, texto: V1, resposta: so(V1, "DIVERGENTE") }),
    sse("regenerando", { versao: 2 }),
    sse("texto", { versao: 2, delta: V2 }),
    sse("resultado", { versao: 2, texto: V2, resposta: so(V2, "CONFERIDA") }),
    sse("final", { versao: 2 }),
  ];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/base") return new Response(JSON.stringify(BASE_LIGADA), { status: 200 });
      if (url === "/api/perguntar") return fluxo();
      if (url === "/api/verificar") return new Response(JSON.stringify(RESULTADO), { status: 200 });
      throw new Error(url);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

async function fazerPergunta(pergunta = "a regra do gato?") {
  const user = userEvent.setup();
  render(<App />);
  await user.type(await screen.findByLabelText(TEXTOS.rotuloPergunta), pergunta);
  await user.click(screen.getByRole("button", { name: TEXTOS.botaoPerguntar }));
  return user;
}

describe("Perguntar", () => {
  it("rn606: durante o streaming, as citações ficam como Conferindo e não há resultado", async () => {
    await fazerPergunta();
    // Só chegou "Pelo art. ": a citação parcial já aparece como Conferindo.
    const marca = await waitFor(() => {
      const m = document.querySelector(".marca[data-estado=CONFERINDO]");
      expect(m).not.toBeNull();
      return m!;
    });
    expect(marca).toHaveTextContent("Conferindo… art.");
    expect(screen.queryByLabelText(TEXTOS.resumo)).not.toBeInTheDocument();
    liberar();
    await screen.findByLabelText(TEXTOS.resumo);
    expect(document.querySelector("[data-estado=CONFERINDO]")).toBeNull();
  });

  it("rn504: mostra a versão que o servidor escolheu e avisa que foi regenerada", async () => {
    liberar();
    await fazerPergunta();
    await screen.findByLabelText(TEXTOS.resumo);
    expect(screen.getByLabelText(TEXTOS.textoMarcado)).toHaveTextContent(V2.slice(16));
    expect(screen.getByTestId("resumo-CONFERIDA")).toHaveTextContent("Conferida 1");
    expect(screen.getByRole("note")).toHaveTextContent(TEXTOS.versaoRegenerada);
  });

  it("rn504: quando fica a primeira versão, a tela volta para ela", async () => {
    partes[partes.length - 1] = sse("final", { versao: 1 });
    liberar();
    await fazerPergunta();
    await screen.findByLabelText(TEXTOS.resumo);
    expect(screen.getByTestId("resumo-DIVERGENTE")).toHaveTextContent("Divergente 1");
    expect(screen.getByRole("note")).toHaveTextContent(TEXTOS.ficouAnterior(1));
  });

  it("rn504: se a regeneração falha, o aviso não diz que a regenerada tinha mais divergentes", async () => {
    partes = [...partes.slice(0, 5), sse("final", { versao: 1 })];
    liberar();
    await fazerPergunta();
    await screen.findByLabelText(TEXTOS.resumo);
    expect(screen.getByRole("note")).toHaveTextContent(TEXTOS.regeneracaoFalhou(1));
  });

  it("fluxo cortado sem final nem erro vira alerta, sem resultado", async () => {
    partes = partes.slice(0, 4);
    liberar();
    await fazerPergunta();
    expect(await screen.findByRole("alert")).toHaveTextContent(TEXTOS.fluxoInterrompido);
    expect(screen.queryByLabelText(TEXTOS.resumo)).not.toBeInTheDocument();
    expect(localStorage.getItem("ipsis.historico.v1")).toBeNull();
  });

  it("rn705: a resposta concluída vai para o histórico do navegador, que pode ser apagado", async () => {
    liberar();
    const user = await fazerPergunta("pergunta guardada?");
    await screen.findByLabelText(TEXTOS.resumo);
    const historico = screen.getByLabelText(TEXTOS.historico);
    expect(within(historico).getByRole("button", { name: "pergunta guardada?" })).toBeInTheDocument();
    expect(localStorage.getItem("ipsis.historico.v1")).toContain("pergunta guardada?");
    await user.click(within(historico).getByRole("button", { name: TEXTOS.apagarHistorico }));
    expect(localStorage.getItem("ipsis.historico.v1")).toBeNull();
    expect(within(historico).getByText(TEXTOS.semHistorico)).toBeInTheDocument();
  });

  it("rn705: o Verificar texto não guarda nada no navegador", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(await screen.findByRole("tab", { name: TEXTOS.abaVerificar }));
    await user.type(screen.getByLabelText(TEXTOS.rotuloEntrada), "texto colado");
    await user.click(screen.getByRole("button", { name: TEXTOS.botaoVerificar }));
    await screen.findByLabelText(TEXTOS.resumo);
    expect(localStorage.length).toBe(0);
  });

  it("erro do servidor no meio do fluxo vira alerta, sem resultado", async () => {
    partes = [sse("texto", { versao: 1, delta: "parcial" }), sse("erro", { detalhe: "Falhou." })];
    liberar();
    await fazerPergunta();
    expect(await screen.findByRole("alert")).toHaveTextContent("Falhou.");
    expect(screen.queryByLabelText(TEXTOS.resumo)).not.toBeInTheDocument();
  });

  it("rn706: com o LLM desligado, a aba fica desativada e a mensagem aparece", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(BASE), { status: 200 })));
    render(<App />);
    expect(await screen.findByText(BASE.aviso_llm!)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("tab", { name: /Perguntar/ })).toBeDisabled());
    expect(screen.getByText(TEXTOS.soRegras)).toBeInTheDocument();
  });
});

describe("lerSse", () => {
  it("guarda o evento incompleto para o próximo pedaço", () => {
    const tudo = sse("texto", { versao: 1, delta: "a" }) + sse("final", { versao: 1 });
    const [e1, resto] = lerSse(tudo.slice(0, 40));
    const [e2] = lerSse(resto + tudo.slice(40));
    expect([...e1, ...e2]).toEqual([
      { tipo: "texto", versao: 1, delta: "a" },
      { tipo: "final", versao: 1 },
    ]);
  });
});
