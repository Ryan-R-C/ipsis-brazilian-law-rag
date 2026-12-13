// Screenshots for the README (docs/imagens/). Needs the built frontend served by the API on
// port 8000 (see docs/memoria/etapa-9.md). The sample text comes from the evaluation set, which
// is generated from the base, so no law text is typed here (RN-806).
//
//   node scripts/screenshots.cjs [output dir]
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..", "..");
const CASES = ["inj-correta-001", "inj-t4-001", "inj-t2-001", "inj-fora_da_base-001"];
const URL = process.env.IPSIS_URL || "http://localhost:8000/";

function sampleText() {
  const file = path.join(ROOT, "backend", "evaluation", "dados", "injetados.jsonl");
  const byId = new Map(
    fs
      .readFileSync(file, "utf8")
      .split("\n")
      .filter(Boolean)
      .map((line) => JSON.parse(line))
      .map((c) => [c.id, c.texto]),
  );
  return CASES.map((id) => byId.get(id)).join(" ");
}

async function detail(page, index, file) {
  await page.locator("ol.lista-citacoes button").nth(index).click();
  await page.waitForSelector("article.detalhe");
  await page.waitForTimeout(300);
  await page.locator("article.detalhe").screenshot({ path: file });
}

(async () => {
  const out = path.resolve(process.argv[2] || path.join(ROOT, "docs", "imagens"));
  const browser = await chromium.launch();
  const page = await browser.newPage({
    viewport: { width: 1280, height: 900 },
    deviceScaleFactor: 2,
    colorScheme: "light",
  });
  await page.goto(URL);
  await page.fill("textarea", sampleText());
  await page.click("button[type=submit]");
  await page.waitForSelector("section.resultado ol.lista-citacoes");
  await page.waitForTimeout(500);
  await page.locator("section.resultado").screenshot({ path: path.join(out, "verificar-resultado.png") });
  await detail(page, 1, path.join(out, "verificar-corrigida.png"));
  await detail(page, 2, path.join(out, "verificar-divergente.png"));
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: path.join(out, "visao-geral.png") });
  await browser.close();
})();
