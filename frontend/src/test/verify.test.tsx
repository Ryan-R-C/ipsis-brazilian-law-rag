import { fireEvent, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Citation, ProvisionDetail, VerifyResponse } from "../api";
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

// Injected by vite-node; Node types are not installed.
declare const __dirname: string;

// Invented names and sentences only (RN-806).
const detail = (id: string, written: string, lines: string[], omitted = 0): ProvisionDetail => ({
  ...RESULT.citacoes[0].dispositivo!,
  id,
  escrito: written,
  linhas: lines.map((texto, i) => ({ id: `${id}.${i}`, rotulo: `R${i}`, texto, nivel: i })),
  linhas_omitidas: omitted,
});

/** The verification answers with the fixture's first citation, changed by `extra`. */
function answerWith(extra: Partial<Citation>) {
  const citacoes = [{ ...RESULT.citacoes[0], ...extra }];
  routes["/api/verificar"] = () => ({ status: 200, json: { ...RESULT, citacoes } });
}

async function verifyAndGetDetail() {
  await verifyText();
  return screen.getByLabelText(TEXTS.detail);
}

describe("Result rules", () => {
  it("rn601: each state has its label, its color class and an icon", async () => {
    const table = [
      ["CONFERIDA", "Conferida", "conferida"],
      ["CORRIGIDA", "Corrigida", "corrigida"],
      ["DIVERGENTE", "Divergente", "divergente"],
      ["FORA_DA_BASE", "Fora da base", "fora"],
    ] as const;
    await verifyText();
    // The stylesheet colors each class: green, blue, yellow and gray.
    for (const [state, label, className] of table) {
      const badge = screen.getByTestId(`summary-${state}`).querySelector(".badge")!;
      expect(badge.querySelector(".badge-label")?.textContent).toBe(label);
      expect(badge.querySelector(".badge-icon")?.textContent?.trim()).toBeTruthy();
      expect(badge).toHaveClass(`badge-${className}`);
    }
  });

  it("rn607: one count for each state, each with its own number", async () => {
    const resumo = { CONFERIDA: 1, CORRIGIDA: 2, DIVERGENTE: 3, FORA_DA_BASE: 4, REFERENCIA_GENERICA: 5 };
    routes["/api/verificar"] = () => ({ status: 200, json: { ...RESULT, resumo } });
    await verifyText();
    for (const [state, count] of Object.entries(resumo)) {
      const label = VISUAL[state as keyof typeof resumo].label;
      expect(screen.getByTestId(`summary-${state}`)).toHaveTextContent(`${label} ${count}`);
    }
  });

  it("rn604: the notice also shows next to a result with no citation", async () => {
    const empty: VerifyResponse = { ...RESULT, resumo: {}, citacoes: [] };
    routes["/api/verificar"] = () => ({ status: 200, json: empty });
    await verifyText();
    expect(screen.getByText(RESULTS_NOTICE)).toBeInTheDocument();
  });

  it.each([
    ["click", (mark: Element) => fireEvent.click(mark)],
    ["mouse over", (mark: Element) => fireEvent.mouseOver(mark)],
  ])("rn602: %s on a marked citation shows its detail", async (_, act) => {
    await verifyText();
    const marked = within(screen.getByLabelText(TEXTS.markedText));
    act(marked.getByRole("button", { name: /art\. 9 do XX/ })); // the DIVERGENTE citation
    expect(within(screen.getByLabelText(TEXTS.detail)).getByText(/Dispositivo inexistente/)).toBeInTheDocument();
  });

  it("rn602_rn608: the detail does not cut an explanation of up to 200 characters", async () => {
    const explicacao = `${"zorbo ".repeat(32)}blimpo.`;
    expect(explicacao.length).toBeLessThanOrEqual(200);
    answerWith({ explicacao });
    const panel = await verifyAndGetDetail();
    expect(within(panel).getByText(explicacao)).toBeInTheDocument();
  });

  it("rn602: every error of the citation", async () => {
    answerWith({
      erros: [
        { codigo: "T3", nome: "erro zorbo" },
        { codigo: "T5", nome: "erro blimpo" },
      ],
    });
    const panel = await verifyAndGetDetail();
    expect(within(panel).getByText(/erro zorbo/)).toBeInTheDocument();
    expect(within(panel).getByText(/erro blimpo/)).toBeInTheDocument();
  });

  it("rn602: the official text with every line, and a notice when lines were left out", async () => {
    answerWith({ dispositivo: detail("zorbo:art1", "zorbo um", ["linha zorbo", "linha blimpo"], 1) });
    const panel = await verifyAndGetDetail();
    expect(within(panel).getByText("linha zorbo")).toBeInTheDocument();
    expect(within(panel).getByText("linha blimpo")).toBeInTheDocument();
    expect(within(panel).getByText(TEXTS.omitted(1))).toBeInTheDocument();
  });

  it("rn602: every candidate, each with its official text", async () => {
    answerWith({
      candidatos: [
        detail("zorbo:art2", "zorbo dois", ["texto do primeiro candidato"]),
        detail("zorbo:art3", "zorbo três", ["texto do segundo candidato"]),
      ],
    });
    const panel = await verifyAndGetDetail();
    for (const [written, text] of [
      ["zorbo dois", "texto do primeiro candidato"],
      ["zorbo três", "texto do segundo candidato"],
    ]) {
      const candidate = within(panel).getByText(written, { selector: "summary" }).closest("details")!;
      expect(candidate).toHaveTextContent(text);
    }
  });

  it("rn505: the copy button copies the server's texto_corrigido", async () => {
    const user = await verifyText();
    await user.click(screen.getByRole("button", { name: TEXTS.copy }));
    await screen.findByText(TEXTS.copied);
    expect(await navigator.clipboard.readText()).toBe(RESULT.texto_corrigido);
  });

  it("rn505: the result stays tied to the text that was sent", async () => {
    const user = await verifyText();
    const shown = screen.getByLabelText(TEXTS.markedText).textContent;
    const box = screen.getByLabelText(TEXTS.inputLabel);
    await user.clear(box);
    await user.type(box, "outro texto inventado");
    expect(screen.getByLabelText(TEXTS.markedText).textContent).toBe(shown);
  });

  it("rn703: reporting a correction sends the report action", async () => {
    const user = await verifyText();
    await user.click(screen.getByRole("button", { name: TEXTS.reportCorrection }));
    await screen.findByText(TEXTS.recorded);
    const report = calls.find((c) => c.url === "/api/reportes");
    expect(report?.body).toEqual({ dispositivo_id: "XX:art2", estado: "CORRIGIDA", erros: ["T3"], acao: "REPORTAR" });
  });

  it("rn703: another correction can still be accepted or reported", async () => {
    const user = await verifyText();
    await user.click(screen.getByRole("button", { name: TEXTS.accept }));
    await screen.findByText(TEXTS.recorded);
    const list = within(screen.getByRole("list", { name: TEXTS.citationList }));
    await user.click(list.getByRole("button", { name: /art\. 3 do XX/ })); // the other correction
    expect(screen.queryByText(TEXTS.recorded)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: TEXTS.accept })).toBeInTheDocument();
  });

  it("rn704: an input of exactly the limit is accepted", async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.type(await screen.findByLabelText(TEXTS.inputLabel), "x".repeat(BASE.limite_caracteres));
    expect(screen.getByRole("button", { name: TEXTS.verifyButton })).toBeEnabled();
  });

  it.each([
    [true, false],
    [false, true],
  ])("rn706: with LLM extraction %s, the rules-only message shows: %s", async (extracao_llm, shown) => {
    // The flag that counts is the extraction one, whatever the Ask tab says.
    routes["/api/base"] = () => ({
      status: 200,
      json: { ...BASE, extracao_llm, perguntar_disponivel: false },
    });
    render(<App />);
    await screen.findByLabelText(TEXTS.inputLabel);
    expect(screen.queryByText(TEXTS.rulesOnly) !== null).toBe(shown);
  });

  it("rn704: a character outside the BMP counts once, not as two UTF-16 units", async () => {
    render(<App />);
    const box = await screen.findByLabelText(TEXTS.inputLabel);
    fireEvent.change(box, { target: { value: "📌".repeat(BASE.limite_caracteres) } });
    expect(screen.getByText(TEXTS.characters(BASE.limite_caracteres, BASE.limite_caracteres))).toBeInTheDocument();
    expect(screen.getByRole("button", { name: TEXTS.verifyButton })).toBeEnabled();
  });

  it("rn601_rn407: the stylesheet gives each state its color, gray for Fora da base", async () => {
    // Vitest leaves CSS imports empty, so the file is read from disk.
    const fs = await import("node:fs" as string);
    const styles: string = fs.readFileSync(`${__dirname}/../styles.css`, "utf8");
    for (const [className, color] of [
      ["conferida", "green"],
      ["corrigida", "blue"],
      ["divergente", "yellow"],
      ["fora", "gray"],
    ]) {
      const rule = `\\.badge-${className},\\s*\\.mark-${className}\\s*\\{[^}]*(?<![-\\w])color:\\s*var\\(--${color}\\)`;
      expect(styles).toMatch(new RegExp(rule));
    }
  });

  // Which state a shared span shows ("estado mais grave") is a code decision
  // (docs/memoria/etapa-6.md), not an RN, so only "not Conferida" is asserted.
  it.each([
    ["CONFERIDA", "DIVERGENTE"],
    ["DIVERGENTE", "CONFERIDA"],
  ] as const)("rn601: a span shared by %s and %s citations is not marked Conferida", async (a, b) => {
    const shared = { ...RESULT.citacoes[0], correcao: null };
    const citacoes: Citation[] = [
      { ...shared, estado: a },
      { ...shared, estado: b },
    ];
    routes["/api/verificar"] = () => ({ status: 200, json: { ...RESULT, citacoes } });
    await verifyText();
    const mark = screen.getByLabelText(TEXTS.markedText).querySelector(".mark")!;
    expect(mark).not.toHaveAttribute("data-state", "CONFERIDA");
    expect(mark).not.toHaveTextContent(VISUAL.CONFERIDA.label);
  });
});
