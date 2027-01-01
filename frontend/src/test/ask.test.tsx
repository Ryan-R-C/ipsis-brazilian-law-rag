import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { parseSse, type VerifyResponse } from "../api";
import { TEXTS } from "../texts";
import { BASE, RESULT } from "./fixtures";

// Synthetic answers (no law text, RN-806).
const V1 = "Pelo art. 9 do XX, vale a regra.";
const V2 = "Pelo art. 1 do XX, vale a regra.";
const BASE_ON = { ...BASE, perguntar_disponivel: true, extracao_llm: true, aviso_llm: null };

const only = (text: string, state: "CONFERIDA" | "DIVERGENTE"): VerifyResponse => {
  const span = text.slice(5, 16);
  const c = { ...RESULT.citacoes[0], inicio: 5, fim: 16, trecho: span, estado: state, correcao: null, candidatos: [] };
  const resumo = { ...RESULT.resumo, CONFERIDA: 0, CORRIGIDA: 0, DIVERGENTE: 0, FORA_DA_BASE: 0, REFERENCIA_GENERICA: 0 };
  resumo[state] = 1;
  return { data_base: "2026-11-30", resumo, citacoes: [c], texto_corrigido: text };
};

const sse = (type: string, data: object) => `event: ${type}\ndata: ${JSON.stringify(data)}\n\n`;

let parts: string[];
let release: () => void;
let pause: Promise<void>;

function stream(): Response {
  const encoder = new TextEncoder();
  const body = new ReadableStream<Uint8Array>({
    async start(ctrl) {
      for (const [i, p] of parts.entries()) {
        if (i === 2) await pause; // the test looks at the screen mid-stream
        ctrl.enqueue(encoder.encode(p));
      }
      ctrl.close();
    },
  });
  return new Response(body, { status: 200, headers: { "content-type": "text/event-stream" } });
}

beforeEach(() => {
  localStorage.clear();
  pause = new Promise((r) => (release = r));
  parts = [
    sse("texto", { versao: 1, delta: V1.slice(0, 10) }),
    sse("conferindo", { versao: 1, trechos: [[5, 16]] }),
    sse("texto", { versao: 1, delta: V1.slice(10) }),
    sse("resultado", { versao: 1, texto: V1, resposta: only(V1, "DIVERGENTE") }),
    sse("regenerando", { versao: 2 }),
    sse("texto", { versao: 2, delta: V2 }),
    sse("resultado", { versao: 2, texto: V2, resposta: only(V2, "CONFERIDA") }),
    sse("final", { versao: 2 }),
  ];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url === "/api/base") return new Response(JSON.stringify(BASE_ON), { status: 200 });
      if (url === "/api/perguntar") return stream();
      if (url === "/api/verificar") return new Response(JSON.stringify(RESULT), { status: 200 });
      throw new Error(url);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

async function askQuestion(question = "a regra do gato?") {
  const user = userEvent.setup();
  render(<App />);
  await user.type(await screen.findByLabelText(TEXTS.questionLabel), question);
  await user.click(screen.getByRole("button", { name: TEXTS.askButton }));
  return user;
}

describe("Ask", () => {
  it("rn606: while streaming, the citations show as Conferindo and there is no result", async () => {
    await askQuestion();
    // Only "Pelo art. " arrived: the partial citation already shows as Conferindo.
    const mark = await waitFor(() => {
      const m = document.querySelector(".mark[data-state=CONFERINDO]");
      expect(m).not.toBeNull();
      return m!;
    });
    expect(mark).toHaveTextContent("Conferindo… art.");
    expect(screen.queryByLabelText(TEXTS.summary)).not.toBeInTheDocument();
    release();
    await screen.findByLabelText(TEXTS.summary);
    expect(document.querySelector("[data-state=CONFERINDO]")).toBeNull();
  });

  it("rn504: shows the version the server chose and says it was regenerated", async () => {
    release();
    await askQuestion();
    await screen.findByLabelText(TEXTS.summary);
    expect(screen.getByLabelText(TEXTS.markedText)).toHaveTextContent(V2.slice(16));
    expect(screen.getByTestId("summary-CONFERIDA")).toHaveTextContent("Conferida 1");
    expect(screen.getByRole("note")).toHaveTextContent(TEXTS.regeneratedVersion);
  });

  it("rn504: when the first version is kept, the screen goes back to it", async () => {
    parts[parts.length - 1] = sse("final", { versao: 1 });
    release();
    await askQuestion();
    await screen.findByLabelText(TEXTS.summary);
    expect(screen.getByTestId("summary-DIVERGENTE")).toHaveTextContent("Divergente 1");
    expect(screen.getByRole("note")).toHaveTextContent(TEXTS.keptEarlier(1));
  });

  it("rn504: if the regeneration fails, the notice does not say the regenerated one had more divergentes", async () => {
    parts = [...parts.slice(0, 5), sse("final", { versao: 1 })];
    release();
    await askQuestion();
    await screen.findByLabelText(TEXTS.summary);
    expect(screen.getByRole("note")).toHaveTextContent(TEXTS.regenerationFailed(1));
  });

  it("a stream cut with neither final nor error becomes an alert, without a result", async () => {
    parts = parts.slice(0, 4);
    release();
    await askQuestion();
    expect(await screen.findByRole("alert")).toHaveTextContent(TEXTS.streamInterrupted);
    expect(screen.queryByLabelText(TEXTS.summary)).not.toBeInTheDocument();
    expect(localStorage.getItem("ipsis.historico.v1")).toBeNull();
  });

  it("rn705: the finished answer goes to the browser history, which can be cleared", async () => {
    release();
    const user = await askQuestion("pergunta guardada?");
    await screen.findByLabelText(TEXTS.summary);
    const history = screen.getByLabelText(TEXTS.history);
    expect(within(history).getByRole("button", { name: "pergunta guardada?" })).toBeInTheDocument();
    expect(localStorage.getItem("ipsis.historico.v1")).toContain("pergunta guardada?");
    await user.click(within(history).getByRole("button", { name: TEXTS.clearHistory }));
    expect(localStorage.getItem("ipsis.historico.v1")).toBeNull();
    expect(within(history).getByText(TEXTS.noHistory)).toBeInTheDocument();
  });

  it("rn705: the history keeps the stored keys, so items saved by earlier versions still open", async () => {
    const stored = { data: "2026-12-01T12:00:00.000Z", pergunta: "pergunta antiga?", texto: V1, resposta: only(V1, "DIVERGENTE") };
    localStorage.setItem("ipsis.historico.v1", JSON.stringify([stored]));
    const user = userEvent.setup();
    render(<App />);
    await user.click(await screen.findByRole("button", { name: "pergunta antiga?" }));
    expect(screen.getByTestId("summary-DIVERGENTE")).toHaveTextContent("Divergente 1");
    release();
    await user.type(screen.getByLabelText(TEXTS.questionLabel), " nova");
    await user.click(screen.getByRole("button", { name: TEXTS.askButton }));
    await screen.findByRole("note");
    const saved = JSON.parse(localStorage.getItem("ipsis.historico.v1")!) as Record<string, unknown>[];
    expect(saved.map((i) => Object.keys(i))).toEqual([
      ["data", "pergunta", "texto", "resposta"],
      ["data", "pergunta", "texto", "resposta"],
    ]);
    expect(saved[1]).toEqual(stored);
  });

  it("rn705: Verificar texto stores nothing in the browser", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(await screen.findByRole("tab", { name: TEXTS.verifyTab }));
    await user.type(screen.getByLabelText(TEXTS.inputLabel), "texto colado");
    await user.click(screen.getByRole("button", { name: TEXTS.verifyButton }));
    await screen.findByLabelText(TEXTS.summary);
    expect(localStorage.length).toBe(0);
  });

  it("a server error mid-stream becomes an alert, without a result", async () => {
    parts = [sse("texto", { versao: 1, delta: "parcial" }), sse("erro", { detalhe: "Falhou." })];
    release();
    await askQuestion();
    expect(await screen.findByRole("alert")).toHaveTextContent("Falhou.");
    expect(screen.queryByLabelText(TEXTS.summary)).not.toBeInTheDocument();
  });

  it("rn706: with the LLM off, the tab is disabled and the message shows", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(BASE), { status: 200 })));
    render(<App />);
    expect(await screen.findByText(BASE.aviso_llm!)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByRole("tab", { name: /Perguntar/ })).toBeDisabled());
    expect(screen.getByText(TEXTS.rulesOnly)).toBeInTheDocument();
  });
});

describe("Ask rules", () => {
  const typeQuestion = async (text: string) => {
    const user = userEvent.setup();
    render(<App />);
    await user.type(await screen.findByLabelText(TEXTS.questionLabel), text);
  };
  const askButton = () => screen.getByRole("button", { name: TEXTS.askButton });

  it("rn702: privacy notice next to the question", async () => {
    render(<App />);
    await screen.findByLabelText(TEXTS.questionLabel);
    expect(screen.getByText(BASE_ON.aviso_privacidade)).toBeInTheDocument();
  });

  it("rn704: a question of exactly the limit is accepted", async () => {
    await typeQuestion("x".repeat(BASE_ON.limite_caracteres));
    expect(askButton()).toBeEnabled();
  });

  it("rn704: a question one character above the limit is blocked", async () => {
    await typeQuestion("x".repeat(BASE_ON.limite_caracteres + 1));
    expect(askButton()).toBeDisabled();
  });

  it("rn704: in a question, a character outside the BMP counts once, not as two UTF-16 units", async () => {
    render(<App />);
    const box = await screen.findByLabelText(TEXTS.questionLabel);
    fireEvent.change(box, { target: { value: "📌".repeat(BASE_ON.limite_caracteres) } });
    expect(askButton()).toBeEnabled();
  });

  it.each([
    ["rn704", 429, "Limite diário zorbo."],
    ["rn706", 503, "Perguntar desligado zorbo."],
  ])("%s: a %i refusal shows the server's message", async (_, status, detalhe) => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/base"
          ? new Response(JSON.stringify(BASE_ON), { status: 200 })
          : new Response(JSON.stringify({ detalhe }), { status }),
      ),
    );
    await askQuestion();
    expect(await screen.findByRole("alert")).toHaveTextContent(detalhe);
  });

  it("rn606: the text streams in, piece after piece", async () => {
    parts = [sse("texto", { versao: 1, delta: "zorbo " }), sse("texto", { versao: 1, delta: "blimpo" })];
    parts.push(sse("erro", { detalhe: "fim" })); // held back by the pause
    await askQuestion();
    await waitFor(() => expect(screen.getByLabelText(TEXTS.markedText)).toHaveTextContent("zorbo blimpo"));
    release();
    await screen.findByRole("alert");
  });

  it("rn606: the Conferindo mark sits on the cited span after an emoji", async () => {
    // Positions are in code points, and the emoji takes two UTF-16 units.
    parts = [
      sse("texto", { versao: 1, delta: "📌 zorbo blimpo fim" }),
      sse("conferindo", { versao: 1, trechos: [[2, 7]] }),
      sse("erro", { detalhe: "fim" }),
    ];
    await askQuestion();
    await waitFor(() => {
      const mark = document.querySelector(".mark[data-state=CONFERINDO]");
      expect(mark?.textContent?.endsWith(" zorbo")).toBe(true);
    });
    release();
    await screen.findByRole("alert");
  });

  it("rn606: the answer has no result while a regeneration is still under way", async () => {
    const chunks = [
      sse("resultado", { versao: 1, texto: V1, resposta: only(V1, "DIVERGENTE") }) +
        sse("regenerando", { versao: 2 }),
      sse("final", { versao: 1 }),
    ];
    // A pull-based stream: the app asks for the second chunk only after handling the first.
    let handled = false;
    let sent = 0;
    const body = new ReadableStream<Uint8Array>(
      {
        async pull(ctrl) {
          if (sent === 1) {
            handled = true;
            await pause;
          }
          ctrl.enqueue(new TextEncoder().encode(chunks[sent++]));
          if (sent === chunks.length) ctrl.close();
        },
      },
      { highWaterMark: 0 },
    );
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string) =>
        url === "/api/base" ? new Response(JSON.stringify(BASE_ON), { status: 200 }) : new Response(body),
      ),
    );
    await askQuestion();
    await waitFor(() => expect(handled).toBe(true));
    expect(screen.queryByLabelText(TEXTS.summary)).not.toBeInTheDocument();
    release();
    await screen.findByLabelText(TEXTS.summary);
  });

  it("rn606: a new question takes the previous result off the screen while it streams", async () => {
    release();
    const user = await askQuestion();
    await screen.findByLabelText(TEXTS.summary);
    pause = new Promise((r) => (release = r));
    await user.click(screen.getByRole("button", { name: TEXTS.askButton }));
    await screen.findByText(TEXTS.generating, { selector: "p" });
    expect(screen.queryByLabelText(TEXTS.summary)).not.toBeInTheDocument();
    release();
    await screen.findByLabelText(TEXTS.summary);
  });
});

describe("parseSse", () => {
  it("keeps the incomplete event for the next chunk", () => {
    const all = sse("texto", { versao: 1, delta: "a" }) + sse("final", { versao: 1 });
    const [e1, rest] = parseSse(all.slice(0, 40));
    const [e2] = parseSse(rest + all.slice(40));
    expect([...e1, ...e2]).toEqual([
      { tipo: "texto", versao: 1, delta: "a" },
      { tipo: "final", versao: 1 },
    ]);
  });
});
