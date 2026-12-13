import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { TEXTOS } from "../texts";
import { VISUAL } from "../states";
import { AVISO_RESULTADOS, BASE, RESULTADO, TEXTO } from "./fixtures";

const PROIBIDOS = ["garantido", "100%", "validado juridicamente", "sem erros"];

type Rota = (corpo: unknown) => { status: number; json: unknown };
let rotas: Record<string, Rota>;
let chamadas: { url: string; corpo: unknown }[];

function responder(status: number, json: unknown): Response {
  return new Response(JSON.stringify(json), { status, headers: { "content-type": "application/json" } });
}

beforeEach(() => {
  chamadas = [];
  rotas = {
    "/api/base": () => ({ status: 200, json: BASE }),
    "/api/verificar": () => ({ status: 200, json: RESULTADO }),
    "/api/reportes": () => ({ status: 204, json: null }),
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const corpo = init?.body ? JSON.parse(String(init.body)) : undefined;
      chamadas.push({ url, corpo });
      const r = rotas[url](corpo);
      return r.status === 204 ? new Response(null, { status: 204 }) : responder(r.status, r.json);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

async function verificarTexto() {
  const user = userEvent.setup();
  render(<App />);
  const caixa = await screen.findByLabelText(TEXTOS.rotuloEntrada);
  await user.type(caixa, TEXTO.slice(0, 50));
  await user.click(screen.getByRole("button", { name: TEXTOS.botaoVerificar }));
  await screen.findByLabelText(TEXTOS.resumo);
  return user;
}

describe("Verificar texto", () => {
  it("rn603: data da base sempre visível", async () => {
    render(<App />);
    expect(await screen.findByText("30/11/2026")).toBeInTheDocument();
  });

  it("rn702: aviso de privacidade junto à entrada", async () => {
    render(<App />);
    expect(await screen.findByText(BASE.aviso_privacidade)).toBeInTheDocument();
  });

  it("rn604: aviso fixo junto aos resultados, exatamente", async () => {
    await verificarTexto();
    expect(screen.getByText(AVISO_RESULTADOS)).toBeInTheDocument();
  });

  it("rn607: resumo com a contagem por estado", async () => {
    await verificarTexto();
    expect(screen.getByTestId("resumo-CORRIGIDA")).toHaveTextContent("Corrigida 2");
    expect(screen.getByTestId("resumo-DIVERGENTE")).toHaveTextContent("Divergente 1");
    expect(screen.getByTestId("resumo-CONFERIDA")).toHaveTextContent("Conferida 0");
  });

  it("rn601: toda marca tem ícone e rótulo, não só cor; a genérica não tem destaque", async () => {
    await verificarTexto();
    const texto = screen.getByLabelText(TEXTOS.textoMarcado);
    const marcas = texto.querySelectorAll(".marca");
    expect(marcas.length).toBeGreaterThan(0);
    for (const m of marcas) {
      const estado = m.getAttribute("data-estado") as keyof typeof VISUAL;
      if (m.querySelector(".marca-selo")) {
        expect(m).toHaveTextContent(VISUAL[estado].rotulo);
        expect(m.textContent).toContain(VISUAL[estado].icone);
      }
    }
    expect([...marcas].some((m) => m.getAttribute("data-estado") === "REFERENCIA_GENERICA")).toBe(false);
    for (const selo of document.querySelectorAll(".selo")) {
      expect(selo.querySelector(".selo-rotulo")?.textContent).toBeTruthy();
    }
  });

  it("rn502: na correção, o original riscado e o novo ao lado; no T5, só o texto entre aspas", async () => {
    await verificarTexto();
    const texto = screen.getByLabelText(TEXTOS.textoMarcado);
    const riscados = [...texto.querySelectorAll("del")].map((d) => d.textContent);
    const novos = [...texto.querySelectorAll("ins")].map((d) => d.textContent);
    expect(riscados).toEqual(["art. 1 do XX", "a raposa"]);
    expect(novos).toEqual(["art. 2º do XX", "a raposa vermelha"]);
  });

  it("rn602: detalhe com texto oficial, link, data da base, erros, correção e candidatos", async () => {
    const user = await verificarTexto();
    let detalhe = screen.getByLabelText(TEXTOS.detalhe);
    expect(within(detalhe).getByText("o gato azul pula o muro")).toBeInTheDocument();
    expect(within(detalhe).getByRole("link", { name: TEXTOS.fonte })).toHaveAttribute("href", "https://fonte.example/x");
    expect(within(detalhe).getByText(/Número trocado/)).toBeInTheDocument();
    expect(within(detalhe).getByText(/30\/11\/2026/)).toBeInTheDocument();
    expect(detalhe.querySelector("del")).toHaveTextContent("art. 1 do XX");

    await user.click(within(screen.getByRole("list", { name: TEXTOS.listaCitacoes })).getAllByRole("button")[1]);
    detalhe = screen.getByLabelText(TEXTOS.detalhe);
    expect(within(detalhe).getByText("art. 8º do XX", { selector: "summary" })).toBeInTheDocument();
    expect(within(detalhe).getByText(/Dispositivo inexistente/)).toBeInTheDocument();
  });

  it("rn703: aceitar envia só dispositivo, estado, erros e ação", async () => {
    const user = await verificarTexto();
    await user.click(screen.getByRole("button", { name: TEXTOS.aceitar }));
    await screen.findByText(TEXTOS.registrado);
    const reporte = chamadas.find((c) => c.url === "/api/reportes");
    expect(reporte?.corpo).toEqual({ dispositivo_id: "XX:art2", estado: "CORRIGIDA", erros: ["T3"], acao: "ACEITAR" });
  });

  it("rn704: contador e bloqueio acima do limite; mensagem do servidor no 429", async () => {
    const user = userEvent.setup();
    rotas["/api/verificar"] = () => ({ status: 429, json: { detalhe: "Limite diário atingido." } });
    render(<App />);
    const caixa = await screen.findByLabelText(TEXTOS.rotuloEntrada);
    await user.type(caixa, "x".repeat(61));
    expect(screen.getByText(TEXTOS.caracteres(61, 60))).toBeInTheDocument();
    expect(screen.getByRole("button", { name: TEXTOS.botaoVerificar })).toBeDisabled();
    await user.clear(caixa);
    await user.type(caixa, "curto");
    await user.click(screen.getByRole("button", { name: TEXTOS.botaoVerificar }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Limite diário atingido.");
  });

  it("rn605: sem vocabulário proibido na tela nem nos textos da interface", async () => {
    await verificarTexto();
    const tela = document.body.textContent!.toLowerCase();
    const fixos = JSON.stringify(TEXTOS).toLowerCase() + JSON.stringify(VISUAL).toLowerCase();
    for (const p of PROIBIDOS) {
      expect(tela).not.toContain(p);
      expect(fixos).not.toContain(p);
    }
  });

  it("aba Perguntar ainda desativada", async () => {
    render(<App />);
    expect(await screen.findByRole("tab", { name: /Perguntar/ })).toBeDisabled();
  });
});
