# Refactoring: notes

This file records what each refactoring phase needs to carry forward. The plan and the rules are in `CLAUDE.md`, under "Refatoração" and "Padrões de código". It is written in English because it is a new document; the older notes stay in Portuguese.

## Safety net (every phase)

- **Tests:** `uv run pytest`, plus `ruff check --no-cache`. The ruff cache once hid three import-order errors; since PR #17, `known-first-party` lists `ipsis` and `avaliacao`.
- **Evaluation:** `uv run python -m avaliacao.rodar`. Compare `resumo.json` with the previous run, ignoring the latency fields. The report `.md` changes only in its latency line; revert it.
- **Base:** rebuild all 12 statutes and compare against a rebuild made with the code of `main`, not against the committed files (see the finding below).
  - The 4 normas.leg.br statutes: `--usar-cache --sem-rede-lexml`.
  - The 8 Planalto statutes: `--sem-rede-lexml`.
  - In a `git worktree` of `main`, symlink `dados/cache`, which is outside git.
- **API smoke test:** `TestClient(criar_app_padrao())` with these variables:
  - `IPSIS_LLM_PROVEDOR=Anthropic`
  - `IPSIS_USAR_EMBEDDINGS=0`
  - `IPSIS_CONSULTAR_LEXML=0`
  - temporary paths for cost and reports

## Phase 1: layers and composition (04/12/2026)

- **`ipsis/assembly.py`** is the composition root. It holds `build_index`, `norm_lookup`, `build_validator`, `make_embedder`, `build_search`, `create_llm_client`, `build_assistant` and `build_api`.
  - `api.main.criar_app_padrao` stays as the uvicorn entry point, and the commands still name it. It imports `build_api` lazily, because `assembly` imports `api.main` (`Contexto`, `criar_app`).
- **`ipsis/environment.py`** replaces `api/ambiente.py`, with English names: `Environment`, `load_environment`, `InvalidConfiguration`, `prices_by_model` and `provider_key_env`.
  - The `IPSIS_*` variable names did not change.
  - `criar_cliente_llm` became `assembly.create_llm_client`.
- **`ipsis/clock.py`** (`today_in_brazil`) and **`ipsis/official_sources.py`** (`require_official_source`, `UnofficialSource`) left `ingestao/coleta.py`. `base/lexml.py` and `citacoes/normalizacao.py` no longer import `ingestao`.
- **LexML lookups:** `MemoizedNormLookup` and `NoNormLookup` moved from `api/main.py` to `base/lexml.py`. `base` must not import `validador`, so `NormLookup` repeats the protocol there.
- **`ingestao/common.py`** holds the types shared by the two adapters: `MetadadosDivergentes`, `MetadadosFonte`, `RelatorioIngestao`, `ResultadoConversao` and `romano_para_int`.
  - They keep their Portuguese names until the ingestion phase. They have about 120 uses, and the fields of `RelatorioIngestao` are JSON keys of the base.
- **Smaller moves:**
  - `count_by_state` (RN-607) lives in `validador/aplicacao.py`. The API used to count by hand, and `rag.assistente.contar` was dead code.
  - `RN_101_ORDER` is derived from `DIPLOMAS_RN` in `base/diplomas_rn.py`, replacing a hand-typed tuple in the validator.
- **Guard rails:**
  - `tests/test_layers.py` checks the import direction between packages, and that `avaliacao/` imports no private (`_name`) symbols from `ipsis`.
  - `tests/test_assembly.py` covers the moved pieces.

### Finding: the committed base is stale in metadata

Rebuilding the base from the cache changes `diplomas.json` and `relatorio_ingestao.json`, with the code of `main` and of this phase alike. The provisions (`*.jsonl`) are identical. Two things differ:

- **Collection dates.** `data_coleta` of CC, CF, CPC and LGPD comes from the cache, which was refreshed on 03/12/2026. The committed files have older dates.
- **Report fields.** The reports of those four statutes lack fields added during stage 2b, such as `anotacoes_corrigidas` and `estrutura_fora_do_padrao`. Rebuilding adds them empty.

The fix is to regenerate the base and commit it in its own PR. The PR has to touch `dados/base/`, which needs confirmation. Until then, phases compare against a rebuild made with `main`.

### Left for later phases

- A third "demote a correction to DIVERGENTE" helper exists, `_sem_correcao` in `validador/aplicacao.py`. Phase 3 should unify it with the two in `validador.py`.
- `romano_para_int` (ingestion) and `citacoes.numeros.de_romano` duplicate RN-304. Before merging them, check that both accept the same inputs, because a merge must not change the base.

### Review (revisor-rn)

The review found nothing blocking. Its suggestions were applied as tests:

- The RN-101 order is now pinned.
- `build_api` is tested: one meter for generation and extraction, the ceiling passed to the assistant, the extractor reused in the API context, and the four price variables read.
- `tests/test_layers.py` covers more cases. `validador` may not import `clock` or `environment` (RN-401), and only entry points may import `assembly`.

Left as is: `avaliacao/rodar.py` now imports `ipsis.assembly`, which pulls `fastapi` and the LLM modules into the deterministic evaluation without calling them. Splitting the validator wiring from the LLM wiring is an option for phase 2.

## Phase 4: Planalto adapter as a package (04/12/2026)

- `ingestion/planalto_html/` replaces the 1,428-line module: `page` (cp1252 decoding, `html.parser`; not `html.py`, which would shadow the standard library), `labels`, `annotations`, `metadata`, `tables` (the closed tables, data and decision comments unchanged), `converter` and `provisions`. Every public name is re-exported by the package's `__init__.py`.
- Split: `_linha` → `_line` plus one handler per step; `_sem_rotulo` → `_unlabeled` and five helpers; `_dispositivo` → `_provision`, `_parent`, `_check_sequence`, `_settle_pending_penalty`; `_montar` → `ProvisionBuilder`. Report side effects keep their order. Every function is at or under complexity 15.
- Two simplifications, both proven equivalent by the review: an unreachable second collective-label check removed, and `not ignorar_risco or nivel is ARTIGO` reduced to `nivel is ARTIGO` (only reached when `ignorar_risco` is true).
- Safety net: base rebuilt byte-identical to the main-code reference. The review also ran `converter_planalto` from main and from the branch on 496 inputs (the 8 real pages, the same with `revogado` flipped, and 480 perturbed copies), with 0 differences in provisions, report and blocks.
- Review (revisor-rn): nothing blocking. Applied: tests patch the tables in `planalto_html.tables`, the comments in `ingestion/common.py` point there, a comment marks the deliberate fall-through after `_after_provision`, and the docs name the new modules.
