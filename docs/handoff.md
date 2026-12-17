# Handoff: from the cloud sessions to a local Claude Code

Written on 17/12/2026, when the project moved from Claude Code cloud sessions to Claude Code on the owner's machine. Read this together with `CLAUDE.md`, which stays the source of truth for rules, conventions and commands. This file adds what a new session needs and does not find there: how to set up the machine, how the owner likes to work, where the project stands, and the techniques used to prove "no behavior change".

## 1. Where to look

| Need | File |
| --- | --- |
| Rules, conventions, layers, glossary, commands, project status | `CLAUDE.md` |
| Specification (RN-xxx); change only on the owner's request | `docs/regras-de-negocio.md` |
| Product decisions and their reasons | `docs/questoes-de-produto.md` |
| Per-stage memory: decisions, traps, source quirks | `docs/memoria/etapa-*.md` |
| Refactoring phases 1 to 8i and how each was verified | `docs/memoria/refactoring.md` |
| Portfolio README (bilingual), with the numbers block generated from `resumo.json` | `README.md` |
| Environment variables | `.env.example` |
| Claude Code setup: permissions, formatting hook, `revisor-rn` agent, `/proxima-etapa` and `/implementar-rn` skills | `.claude/` |

The RN and the product decisions are complete for what is built. Every user decision taken in the sessions is recorded either in the RN (v1.0 to v1.7), in `CLAUDE.md` ("Estado atual"), or in the memory files. Nothing decided in chat is missing from them.

## 2. Machine setup

### Prerequisites

- git and the GitHub CLI (`gh`, optional, for PRs).
- [uv](https://docs.astral.sh/uv/getting-started/installation/). It installs Python 3.12 by itself (`requires-python = ">=3.12,<3.13"`).
- Node 22 with npm (the CI uses Node 22).
- `python3` on the PATH: the Claude Code formatting hook runs `python3 .claude/hooks/formatar_python.py`. On Windows, where only `python` may exist, use WSL or make `python3` available; without it the hook fails on every edit.
- Optional: Playwright with Chromium, only to redo the README screenshots (`frontend/scripts/screenshots.cjs`).

### Install and check

```bash
git clone https://github.com/Ryan-R-C/ipsis-brazilian-law-rag.git
cd ipsis-brazilian-law-rag/backend
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run python -m evaluation.run --sem-gravar
cd ../frontend
npm install
npm run typecheck && npm test && npm run build
```

Expected on a fresh clone (main at `99c9269`, after PR #38):

- backend: 857 passed, 32 skipped. The skipped ones are the `source` tests, which need `dados/cache/` (outside git; it appears after a networked ingestion of the normas.leg.br statutes).
- evaluation: 440/440 states equal to the gold label, 75 corrections, 0 wrongful corrections.
- frontend: 24 tests.

### Environment variables

```bash
cp .env.example .env
```

Fill `.env` at the repository root. The backend does **not** load `.env` by itself (there is no dotenv), so pass it explicitly:

```bash
cd backend
uv run --env-file ../.env uvicorn --factory ipsis.api.main:create_default_app --reload --no-access-log
```

- `IPSIS_LLM_PROVEDOR` is required (RN-702): the API does not start without it.
- With no provider key, no `IPSIS_TETO_CUSTO_MENSAL_USD` or no prices, Verificar texto runs by rules only and Perguntar stays off (RN-706). That mode is enough to develop and to run all tests.
- The provider key goes only in `.env` (`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` or `MOONSHOT_API_KEY`). `.claude/settings.json` denies reading `.env`, on purpose.
- The first API start computes the RAG embeddings (about 1.5 min; fastembed downloads its model once, so it needs network). `uv run python -m ipsis.rag` precomputes them into `dados/cache/`.

Open `http://localhost:8000` after `npm run build` (the API serves `frontend/dist`), or run `npm run dev` in `frontend/` for Vite with `/api` proxied to port 8000.

### Data that is not in git

- `dados/cache/`: raw sources downloaded by the ingestion and the embeddings. Rebuildable.
- `dados/*.sqlite`: monthly spending (RN-706) and correction reports (RN-703). Created on demand.
- `backend/evaluation/dados/t8_rotulos.jsonl` and `relatorios/t8_amostra-*.jsonl`: LLM output for the T8 experiment (RN-701), kept local.

The 8 Planalto statutes are rebuilt from `dados/fontes/planalto/` (versioned HTML with SHA-256 in the manifest), with no network. The 4 normas.leg.br statutes (CC, CF, CPC, LGPD) need network or `--usar-cache`. The Planalto site refused connections from the cloud; the owner downloaded those pages in a browser. From a home connection it may work, but the versioned files are the reference: replacing them is a data decision, not a refactoring.

## 3. How the owner works

These preferences came up in the sessions. Keep following them unless the owner says otherwise:

- **Language.** Talk to the owner in Portuguese. Code, commit messages, PR bodies and new documents are in English. Existing Portuguese documents stay in Portuguese.
- **One PR per stage, phase or standalone change**, from a `claude/<topic>` branch off `main`. The PR body has the summary, the RN covered, the evaluation numbers and the decisions taken.
- **The owner merges on GitHub** (merge commit). Never merge yourself. When a phase depends on the previous one, wait for the merge before starting it.
- **Commits do not need permission** ("pode commitar, não me pergunte mais"). Pushing a branch and opening its PR is the normal end of a task.
- **Ask before deciding contracts or rules**: any RN ambiguity, API JSON fields, `dados/` keys, user-facing texts. Translations of code never changed those.
- **Never commit a rebuilt base** that changed by accident (for example, only the collection date). Base changes come only from an intended ingestion.
- **Do not commit the dated evaluation report** (`relatorios/<date>.md`) produced by a check run. Use `--sem-gravar`, or delete the file.
- **`revisor-rn`** reviews every change to `base/`, `citations/` or `validator/` before it is called done.
- Do not put model identifiers in commits, PRs or code comments.

## 4. Where the project stands

### Done

- The 9 implementation stages, including 2b/2c (the 8 Planalto statutes). The base has 12 statutes with 0 ingestion errors.
- The refactoring plan: phases 1 to 7 and the translation phases 8a to 8i. The whole codebase is in English (backend, evaluation, tests, frontend). Contracts and data kept their Portuguese keys through explicit mappings. Last PRs: #36 (evaluation), #37 (tests), #38 (frontend), all merged.

### Pending, waiting on the owner or on a key

1. **Real baseline run (RN-807) and T8 experiment (RN-408).** Needs a provider key, a cap and prices; then a person labels the T8 sample. Command in `CLAUDE.md`. Then put the numbers in the README (`evaluation.readme` only rewrites the validator block; the baselines section is written by hand).
2. **RN-802:** real LLM answers and documents, labeled by a person, to measure extraction recall and the validator outside the generated set. Today's numbers measure consistency with the RN on injected errors only, and the README says so.
3. **RN-701 × RN-802:** the T8 sample stores sentences generated by the LLM. They are kept out of git, but the RN still have no explicit evaluation exception. This is a product decision.
4. **Human spot check of the base**, by sampling (stage 2b).
5. **Open cases from the v1.7 review** (product decision; see `docs/memoria/etapa-2b.md`).

### Pending, no dependency

1. Issue #1: more continuation-paragraph cases in the base tests (CC/1916, CPC/1973).
2. The versioned base has stale metadata (collection date of the 4 normas.leg.br statutes, newer report fields), found in refactoring phase 1. The provisions are identical. Fix it in its own PR, with a deliberate rebuild.
3. Two README screenshots (`docs/imagens/verificar-divergente.png`, `visao-geral.png`) no longer match what `main` renders; the other two match pixel for pixel. Regenerate them with `frontend/scripts/screenshots.cjs`.
4. Known limits, listed in the memory files: the per-IP limit and the cost cap are per process; search quality is not measured; LexML lookup for LC and DL; Planalto lines without labels (tables, formulas) stay out and are counted; CPP arts. 194 and 611 are missing from the source.

## 5. Techniques for "no behavior change"

The refactoring proved each phase with a safety net. The helper scripts lived in the session scratchpad and are gone, but they are short to rebuild:

- **Base:** rebuild with `--usar-cache` (4 normas.leg.br statutes) and from the local sources (8 Planalto ones), then compare byte for byte with `dados/base/`.
- **Evaluation:** `evaluation.run` must give the same `resumo.json` (latencies aside) and 0 wrongful corrections. `evaluation.generator --sem-rede` must rebuild `injetados.jsonl` byte for byte.
- **API:** run a few thousand texts (cases from the set, extraction inputs) through `/api/verificar`, `/api/base`, `/api/reportes` and `/api/perguntar` (fake LLM) before and after, and compare the JSON.
- **Renames:** apply a reviewed old→new map with a token-level renamer (Python `tokenize`, NAME tokens only, so strings are untouched). Then align each file's token stream with the previous commit to list every case where two old names became one new name. Strings inside type annotations (`-> "_Fluxo"`) are not NAME tokens and need a manual pass.
- **Tests:** the same collected test ids, mapped one to one through the name map.
- **Frontend:** a temporary vitest file renders the main states of the app with fake data and saves `innerHTML`. Compare before and after, applying the class, id, test id and attribute map. The screenshots script must render the same PNGs as `main`.
- **Trap:** a word-level rename of test code also renames object keys that stand for API data (`estado`, `detalhe`). Rename object literals that carry API or `dados/` data by hand.

## 6. Repository facts that are easy to miss

- `.claude/settings.json` pre-approves `npm run lint`, a script that does not exist, and `npm run test *`, which does not match `npm test`. Suggested fix, for the owner to approve because it touches permissions: replace `Bash(npm run lint)` with `Bash(npm test)` and `Bash(npm run typecheck)`.
- `.claude/worktrees/` may hold old worktrees from cloud subagents (not in git). They can be deleted.
- `tests/test_readme.py` fails when the README numbers block is out of date with `resumo.json`. After an evaluation change, run `uv run python -m evaluation.readme`.
- `npm run gen:api` regenerates `frontend/openapi.json` and `src/api.gen.ts` and needs the backend environment (`uv`). The CI runs `check:api`.
- The CI (`.github/workflows/ci.yml`) compares the evaluation with the target branch's `resumo.json` and fails if wrongful corrections go up (RN-808).
