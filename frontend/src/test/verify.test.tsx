import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import { TEXTS } from "../texts";
import { VISUAL } from "../states";
import { BASE, RESULT, RESULTS_NOTICE, TEXT } from "./fixtures";

const FORBIDDEN = ["garantido", "100%", "validado juridicamente", "sem erros"];

type Route = (body: unknown) => { status: number; json: unknown };
let routes: Record<string, Route>;
let calls: { url: string; body: unknown }[];

function respond(status: number, json: unknown): Response {
  return new Response(JSON.stringify(json), { status, headers: { "content-type": "application/json" } });
}

beforeEach(() => {
  calls = [];
  routes = {
    "/api/base": () => ({ status: 200, json: BASE }),
    "/api/verificar": () => ({ status: 200, json: RESULT }),
    "/api/reportes": () => ({ status: 204, json: null }),
  };
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      calls.push({ url, body });
      const r = routes[url](body);
      return r.status === 204 ? new Response(null, { status: 204 }) : respond(r.status, r.json);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

async function verifyText() {
  const user = userEvent.setup();
  render(<App />);
  const box = await screen.findByLabelText(TEXTS.inputLabel);
  await user.type(box, TEXT.slice(0, 50));
  await user.click(screen.getByRole("button", { name: TEXTS.verifyButton }));
  await screen.findByLabelText(TEXTS.summary);
  return user;
}

describe("Verify text", () => {
  it("rn603: base date always visible", async () => {
    render(<App />);
    expect(await screen.findByText("30/11/2026")).toBeInTheDocument();
  });

  it("rn702: privacy notice next to the input", async () => {
    render(<App />);
    expect(await screen.findByText(BASE.aviso_privacidade)).toBeInTheDocument();
  });

  it("rn604: fixed notice next to the results, verbatim", async () => {
    await verifyText();
    expect(screen.getByText(RESULTS_NOTICE)).toBeInTheDocument();
  });

  it("rn607: summary with the count by state", async () => {
    await verifyText();
    expect(screen.getByTestId("summary-CORRIGIDA")).toHaveTextContent("Corrigida 2");
    expect(screen.getByTestId("summary-DIVERGENTE")).toHaveTextContent("Divergente 1");
    expect(screen.getByTestId("summary-CONFERIDA")).toHaveTextContent("Conferida 0");
  });

  it("rn601: every mark has an icon and a label, not only color; the generic one has no highlight", async () => {
    await verifyText();
    const text = screen.getByLabelText(TEXTS.markedText);
    const marks = text.querySelectorAll(".mark");
    expect(marks.length).toBeGreaterThan(0);
    for (const m of marks) {
      const state = m.getAttribute("data-state") as keyof typeof VISUAL;
      if (m.querySelector(".mark-badge")) {
        expect(m).toHaveTextContent(VISUAL[state].label);
        expect(m.textContent).toContain(VISUAL[state].icon);
      }
    }
    expect([...marks].some((m) => m.getAttribute("data-state") === "REFERENCIA_GENERICA")).toBe(false);
    for (const badge of document.querySelectorAll(".badge")) {
      expect(badge.querySelector(".badge-label")?.textContent).toBeTruthy();
    }
  });

  it("rn502: in a correction, the original struck through and the new one next to it; in T5, only the quoted text", async () => {
    await verifyText();
    const text = screen.getByLabelText(TEXTS.markedText);
    const struck = [...text.querySelectorAll("del")].map((d) => d.textContent);
    const added = [...text.querySelectorAll("ins")].map((d) => d.textContent);
    expect(struck).toEqual(["art. 1 do XX", "a raposa"]);
    expect(added).toEqual(["art. 2º do XX", "a raposa vermelha"]);
  });

  it("rn602: detail with official text, link, base date, errors, correction and candidates", async () => {
    const user = await verifyText();
    let detail = screen.getByLabelText(TEXTS.detail);
    expect(within(detail).getByText("o gato azul pula o muro")).toBeInTheDocument();
    expect(within(detail).getByRole("link", { name: TEXTS.source })).toHaveAttribute("href", "https://fonte.example/x");
    expect(within(detail).getByText(/Número trocado/)).toBeInTheDocument();
    expect(within(detail).getByText(/30\/11\/2026/)).toBeInTheDocument();
    expect(detail.querySelector("del")).toHaveTextContent("art. 1 do XX");

    await user.click(within(screen.getByRole("list", { name: TEXTS.citationList })).getAllByRole("button")[1]);
    detail = screen.getByLabelText(TEXTS.detail);
    expect(within(detail).getByText("art. 8º do XX", { selector: "summary" })).toBeInTheDocument();
    expect(within(detail).getByText(/Dispositivo inexistente/)).toBeInTheDocument();
  });

  it("rn703: accepting sends only provision, state, errors and action", async () => {
    const user = await verifyText();
    await user.click(screen.getByRole("button", { name: TEXTS.accept }));
    await screen.findByText(TEXTS.recorded);
    const report = calls.find((c) => c.url === "/api/reportes");
    expect(report?.body).toEqual({ dispositivo_id: "XX:art2", estado: "CORRIGIDA", erros: ["T3"], acao: "ACEITAR" });
  });

  it("rn704: counter and blocking above the limit; server message on 429", async () => {
    const user = userEvent.setup();
    routes["/api/verificar"] = () => ({ status: 429, json: { detalhe: "Limite diário atingido." } });
    render(<App />);
    const box = await screen.findByLabelText(TEXTS.inputLabel);
    await user.type(box, "x".repeat(61));
    expect(screen.getByText(TEXTS.characters(61, 60))).toBeInTheDocument();
    expect(screen.getByRole("button", { name: TEXTS.verifyButton })).toBeDisabled();
    await user.clear(box);
    await user.type(box, "curto");
    await user.click(screen.getByRole("button", { name: TEXTS.verifyButton }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Limite diário atingido.");
  });

  it("rn605: no forbidden vocabulary on screen or in the interface texts", async () => {
    await verifyText();
    const screenText = document.body.textContent!.toLowerCase();
    const fixed = JSON.stringify(TEXTS).toLowerCase() + JSON.stringify(VISUAL).toLowerCase();
    for (const p of FORBIDDEN) {
      expect(screenText).not.toContain(p);
      expect(fixed).not.toContain(p);
    }
  });

  it("Ask tab still disabled", async () => {
    render(<App />);
    expect(await screen.findByRole("tab", { name: /Perguntar/ })).toBeDisabled();
  });
});
