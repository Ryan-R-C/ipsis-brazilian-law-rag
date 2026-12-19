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

- Decision (19/12/2026, owner): no rebuild. The provisions and the source hashes are the same; a rebuild would only add empty report keys and move the collection date of the 4 statutes to 03/12/2026, and with it the base date shown to users (RN-109), from 30/11/2026. The base date stays 30/11/2026.

### Left for later phases

- A third "demote a correction to DIVERGENTE" helper exists, `_sem_correcao` in `validador/aplicacao.py`. Phase 3 should unify it with the two in `validador.py`.
- `romano_para_int` (ingestion) and `citacoes.numeros.de_romano` duplicate RN-304. Before merging them, check that both accept the same inputs, because a merge must not change the base.

### Review (revisor-rn)

The review found nothing blocking. Its suggestions were applied as tests:

- The RN-101 order is now pinned.
- `build_api` is tested: one meter for generation and extraction, the ceiling passed to the assistant, the extractor reused in the API context, and the four price variables read.
- `tests/test_layers.py` covers more cases. `validador` may not import `clock` or `environment` (RN-401), and only entry points may import `assembly`.

Left as is: `avaliacao/rodar.py` now imports `ipsis.assembly`, which pulls `fastapi` and the LLM modules into the deterministic evaluation without calling them. Splitting the validator wiring from the LLM wiring is an option for phase 2.

## Phase 2: API in modules (04/12/2026)

- `api/main.py` only wires the app. `criar_app`, `criar_app_padrao` and `Contexto` stay importable from it.
- New modules: `context.py` (`Contexto`, `ask_available`), `middleware.py` (`BodySizeLimit`, RN-704; `ErrorsWithoutText`, RN-701), `request_limits.py` (`client_ip`, `refuse_over_limit`), `serialization.py` (`VerificationSerializer`) and `routes/` with one `APIRouter` per endpoint, included in the old order.
- Each provision's detail is built once per response, cached by ID (`test_rn602_detail_built_once_per_response`).
- The 413 text moved to `api/textos.py` (`CORPO_GRANDE_DEMAIS`), same wording.
- Safety net: the OpenAPI schema and the smoke-test responses (base, verificar, 413, 422, 503) are byte-identical before and after. Route function names and docstrings stay in Portuguese, because FastAPI builds operation IDs and descriptions from them.
- The two RN-701 log lines now come from the loggers `ipsis.api.middleware` and `ipsis.api.routes.ask`; the messages are the same, and nothing configures loggers by name.
## Phase 7: frontend (04/12/2026)

- **API types from OpenAPI.** `frontend/scripts/api-types.mjs` builds the app with `criar_app_padrao()` (smoke-test env), writes `frontend/openapi.json` (sorted keys) and generates `frontend/src/api.gen.ts` with `openapi-typescript` (pinned). `api.ts` re-exports the generated types under the old names.
  - `npm run gen:api` regenerates; `check:api` (uv + Node) fails when either file is stale; `check:api:types` (Node only) checks `api.gen.ts` against the committed `openapi.json`. CI runs both.
  - The schema carries the route and model docstrings as descriptions, so changing a route docstring or function name means running `gen:api`.
  - Kept hand-written: the SSE events of `/api/perguntar` (not in the schema) and the report body (the frontend sends error codes typed as `string`).
  - `resumo` is narrowed to `Partial<Record<Estado, number>>`; `Correcao.motivo` became `TipoErro`.
- **Perguntar.** The stream state is a reducer in `hooks/useAskStream.ts`; the form and history state are a second reducer in `Perguntar.tsx`. The rendered DOM was compared byte for byte with main's at 8 points of both tabs.
- Internals translated; every exported name, the test files and the CSS classes stay for phase 8.
## Phase 3: validator (04/12/2026)

- `validator/outcomes.py`: `incomplete_out_of_base` (FORA_DA_BASE with VERIFICACAO_INCOMPLETA, formerly built in four places: 1c, statute not ingested, chained suffix, nonstandard structure) and `demote_correction` (CORRIGIDA → DIVERGENTE). The latter replaces the three demotion helpers, including `_sem_correcao`; each caller passes its own reason (CORRECAO_LLM, CORRECAO_EM_LISTA, CORRECAO_NAO_APLICAVEL), and the list case passes the target as written in the correction.
- One method per RN-402 step, called in the rule's order. The chain of deciding checks compares with `is not None`, never truthiness, so a future `__len__` on `ResultadoValidacao` cannot skip a step.
- Safety net: every validator result compared field by field on 880+ texts (main vs branch), identical; `resumo.json` identical.
- Review (revisor-rn): nothing blocking. Applied: explicit `is not None` chain, an explicit raise instead of `assert` in `demote_correction`, and the three demotion tests now pin their explanation reason.
- Left: step 7 builds the "Alterado nos últimos {n} dias." text inline; the same text exists as a supplement in `explicacoes.py`.
## Phase 5: extraction (04/12/2026)

- `_extrair_paragrafo` (complexity 25) became the private class `_ParagraphExtractor`. `extract()` calls the six steps in the original order: chains with the statute after them, statutes before a chain, statute shared by a list, inheritance (RN-204), quoted text (RN-206, `_quoted_text`) and citations. The LLM checks (`_check_llm_item`, `_quoted_text_position`) and `_has_uncovered_hint` were split out; the highest complexity left in the file is 10.
- Tests in `test_citacoes_extracao.py` keep their `test_rnXXX_` prefix, with the rest in English; inputs unchanged.
- An invalid LLM response now logs the type `_InvalidFormat` (was `_FormatoInvalido`).
- Safety net: extraction output compared on more than 30,000 texts (tests, evaluation set, questions, every provision text), identical; round-trip tests pass; `resumo.json` identical.
- Review (revisor-rn): nothing blocking, confirmed by its own differential run on 47,785 texts. Applied: `_Span` made private and step 5 became the method `_quoted_text`.
- Found on main, fixed in its own PR: a provision at the very end of a text followed by a space raised `IndexError` (`/api/verificar` answered 500).
## Phase 4: Planalto adapter as a package (04/12/2026)

- `ingestion/planalto_html/` replaces the 1,428-line module: `page` (cp1252 decoding, `html.parser`; not `html.py`, which would shadow the standard library), `labels`, `annotations`, `metadata`, `tables` (the closed tables, data and decision comments unchanged), `converter` and `provisions`. Every public name is re-exported by the package's `__init__.py`.
- Split: `_linha` → `_line` plus one handler per step; `_sem_rotulo` → `_unlabeled` and five helpers; `_dispositivo` → `_provision`, `_parent`, `_check_sequence`, `_settle_pending_penalty`; `_montar` → `ProvisionBuilder`. Report side effects keep their order. Every function is at or under complexity 15.
- Two simplifications, both proven equivalent by the review: an unreachable second collective-label check removed, and `not ignorar_risco or nivel is ARTIGO` reduced to `nivel is ARTIGO` (only reached when `ignorar_risco` is true).
- Safety net: base rebuilt byte-identical to the main-code reference. The review also ran `converter_planalto` from main and from the branch on 496 inputs (the 8 real pages, the same with `revogado` flipped, and 480 perturbed copies), with 0 differences in provisions, report and blocks.
- Review (revisor-rn): nothing blocking. Applied: tests patch the tables in `planalto_html.tables`, the comments in `ingestion/common.py` point there, a comment marks the deliberate fall-through after `_after_provision`, and the docs name the new modules.

## Phase 6: tests and lint (04/12/2026)

- **RN-701 helper.** `ipsis/privacy.py` holds `log_failure(logger, what, exc, *, level=WARNING)`, which logs `"<what>: <ExceptionType>"` and nothing else. The nine failure logs in `src/` go through it, with the same messages and levels. `tests/test_privacy.py` checks that the helper never logs the message or the traceback, and scans `src/` and `avaliacao/` (AST) so that no `log.warning`, `log.error`, `log.exception` or `exc_info` is written outside it. `log.info` with counts stays allowed.
- **Session index.** `conftest.py` has `indice_base`, the validator's index over `dados/base/`, built once per session through `assembly.build_index`. It replaced three builds (the v1.6 real-base tests, the assembly test and the evaluation-set validator, through a new `indice` parameter of `avaliacao.rodar.montar_validador`). Shared, so no test may change it. `test_avaliacao_conjunto.py` keeps its own module index, because it uses the generator's `IndiceBase` (`avaliacao/gerador/trechos.py`), a different class.
- **One `ConsultaFalsa`.** The fake `ConsultaNormas` moved from `test_validador.py` to `conftest.py`; seven test files imported it from there. The generator's fake, which implements `ConsultaLexml` and had the same name, became `ConsultaLexmlFalsa`, also in `conftest.py`.
- **C901.** The ruff rule set now has `C90` with `max-complexity = 15`. Nothing exceeded it after phases 3 to 5.
- Review (revisor-rn): nothing blocking. Applied: the scan also requires a constant `what` in `log_failure`, catches any logger name (`_log`, `self.logger`, `getLogger(...)`), `.log(...)`, `stack_info`, and `info`/`debug` with non-constant arguments, with a test that each pattern is flagged; `indice_base` checks at teardown that no test changed it; the `indice_real` alias was removed.
- Not covered by the scan: `print`, `warnings.warn` and exception messages. Today no log records a message and the API answers with fixed texts.
- Left for phase 8: the fake repository `_repo` and the `F_*` constants still live in `test_validador.py` and are imported by other test files.

## Phase 8a: `llm/` and `rag/` in English (05/12/2026)

Phase 8 is split into one PR per package group, in order: rag+llm, domain+base, citations, validator, ingestion, api, avaliacao, tests, frontend (user decision). Scope: names, not fields. Classes, functions, modules and variables become English; dataclass fields that are JSON keys in `dados/`, API JSON fields and `resumo.json` keys stay.

- Modules: `llm/cliente.py` → `client.py`, `provedores.py` → `providers.py`, `compativel_openai.py` → `openai_compatible.py`, `extrator.py` → `extractor.py`, `juiz.py` → `judge.py`; `rag/assistente.py` → `assistant.py`, `busca.py` → `search.py`.
- Names: `ModeloDeTexto` → `TextModel` (`generate`, `generate_json`), `ClienteAnthropic` → `AnthropicClient`, `ClienteCompativelOpenAI` → `OpenAICompatibleClient`, `Precos`/`Uso`/`Medidor` → `Prices`/`Usage`/`Meter`, `ExtratorPorLLM` → `LLMExtractor`, `JuizPorLLM` → `LLMJudge`, `Assistente` → `Assistant` (`answer`, `draft`), `BuscaHibrida` → `HybridSearch` (`retrieve`), events `TextDelta`, `Checking`, `Result`, `Regenerating`, `Final`.
- Kept on purpose:
  - every prompt sent to the LLM, the JSON schema keys and the `json_schema` name;
  - the SSE event names and JSON keys (`versao`, `delta`, `trechos`, `texto`, `resposta`); `api/routes/ask.py` maps the English fields to them explicitly;
  - protocol methods owned by untranslated packages: `extrair` (`ExtratorLLM`, citations), `julgar` (`JuizT8`, validator), `buscar` (`BuscaAfirmacao`, validator). They change with their owners in 8c and 8d;
  - the judge's result keys `veredito` and `justificativa` (read by the T8 evaluation);
  - the embeddings cache file name and hash inputs, so existing caches stay valid;
  - log messages (RN-701 constants) and the provider error text, which can reach the user.
- Tests keep their Portuguese names until phase 8h; only the imported names and attributes changed.
- Safety net: 832 tests, ruff, mypy; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged; OpenAPI unchanged (`check:api`); API smoke test with `/api/base`, `/api/verificar` and `/api/perguntar` (503 without ceiling).

## Phase 8b: `domain/` and `base/` in English (05/12/2026)

- Modules: `domain/modelos.py` → `models.py`; `base/apelidos.py` → `aliases.py`, `arquivos.py` → `files.py`, `diplomas_rn.py` → `rn_statutes.py`, `repositorio.py` → `repository.py`.
- Domain: `Diploma` → `Statute`, `Dispositivo` → `Provision`, `BlocoAlteracao` → `AmendmentBlock`, `Citacao` → `Citation`, `Correcao` → `Correction`, `ResultadoValidacao` → `ValidationResult`.
- Enums: `TipoDiploma` → `StatuteType`, `StatusDispositivo` → `ProvisionStatus`, `NivelDispositivo` → `ProvisionLevel`, `TipoCitacao` → `CitationType`, `MetodoExtracao` → `ExtractionMethod`, `EstadoCitacao` → `CitationState`, `TipoErro` → `ErrorType`, `Aviso` → `ValidationWarning`.
  - Member names follow the glossary (`ProvisionStatus.IN_FORCE = "VIGENTE"`, `ProvisionLevel.CLAUSE = "INCISO"`); the values are data and do not change.
  - The citation states, T1–T9 and the warnings keep the RN names as members.
- Base:
  - `BaseRepository` (`list_statutes`, `get_provision`, `children`, `base_date`, `amendment_blocks`, `nonstandard_structure`…) and `SqliteRepository.build`/`open`;
  - `canonical_id`, `resolve_alias`, `statutes_by_number`, `RN_STATUTES`, `REPEALED_STATUTES`;
  - LexML: `LexmlAnswer` (`exists`, `title`, `queried_at`), `LexmlResolver`, `StoredLookup`, `StoredDates`, `LexmlNormLookup`.
- Kept on purpose:
  - dataclass fields, which are the JSON keys of `dados/base/`;
  - the evidence keys and the JSON keys of the stored LexML answers;
  - the SQLite table names, which exist only in the generated database;
  - `existe`, the method of the validator's `ConsultaNormas` protocol, which changes in 8d;
  - the API's own `Diploma` schema, which changes in 8f.
- OpenAPI: pydantic names an enum schema after its class, so `EstadoCitacao`, `TipoErro`, `MetodoExtracao` and `StatusDispositivo` became `CitationState`, `ErrorType`, `ExtractionMethod` and `ProvisionStatus`. The JSON on the wire is unchanged; `frontend/src/api.ts` follows the new name.
- Method: a token-level rename (NAME tokens only, `Class.MEMBER` pairs for enum members, dotted module paths), then the attribute and keyword fixes that mypy and pytest pointed at. The tool also renamed the API's own `Diploma` schema; that was reverted.
- Safety net:
  - 832 tests, ruff and mypy;
  - evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged;
  - the base rebuilt from main and from the branch (all 12 statutes) is byte-identical;
  - `/api/base` and `/api/verificar` on 5 texts give byte-identical responses on main and on the branch;
  - frontend typecheck, tests and `check:api`.

## Phase 8c: `citations/` in English (05/12/2026)

- Modules: `diplomas.py` → `statutes.py`, `dispositivos.py` → `provisions.py`, `escrita.py` → `writing.py`, `extracao.py` → `extraction.py`, `normalizacao.py` → `normalization.py`, `numeros.py` → `numerals.py`, `texto.py` → `text.py`.
- Names:
  - extraction: `extrair_por_regra` → `extract_by_rule`, `extrair` → `extract_citations` (keyword `llm_extractor`), `ExtratorLLM` → `LLMCitationExtractor` with the method `extract` (the LLM extractor and the test fakes follow), `CitacaoLLM` → `LLMCitation`, `ResultadoExtracao` → `ExtractionResult`;
  - normalization: `normalizar` → `normalize_citation` (keyword `today`), `CitacaoNormalizada` → `NormalizedCitation`, `ler_dispositivo` → `read_provision`;
  - readers: `LeitorDeDiploma` → `StatuteReader`, `LeitorDeDispositivo` → `ProvisionReader`, `Mencao`/`TipoMencao` → `Mention`/`MentionType`, `NormaEscrita` → `WrittenNorm`, `resolver_diploma` → `resolve_statute`, `Nivel` → `Level`, `Valor` → `Value`, `Unidade` → `ChainUnit`, `Cadeia` → `Chain`, `Segmentos`/`segmentos` → `Segments`/`segments`, `escrever` → `write_path`, `escrever_id` → `write_id`;
  - numerals and text: `numero_legal` → `legal_number`, `de_romano`/`para_romano` → `from_roman`/`to_roman`, `ano_completo` → `full_year`, `numeros_escritos` → `written_numbers`, `dobrar` → `fold`, `paragrafos` → `paragraphs`, `regioes_entre_aspas` → `quoted_regions`, `termina_frase` → `is_sentence_end` (`ends_sentence` would have shadowed a local), `frases` → `sentences`.
- Fields too (user decision on 09/12/2026, which widens the "names, not fields" scope of phase 8: every property, class, function and comment goes to English):
  - `NormalizedCitation`: `citation`, `statute_id`, `norm`, `unknown_alias`, `possible_statutes`, `path`, `alternative_path`, `impossible_hierarchy`, `invalid_roman`, `unreadable_provision`, `chained_suffix`, and the properties `provision_id` and `alternative_reading_id`; `ResolvedStatute` the same;
  - `Mention` (`start`, `end`, `type`), `WrittenNorm` (`type`, `number`, `year`), `Value` (`raw`, `number`, `roman`, `letter`, `suffix`, `sole`), `ChainUnit` (`level`, `values`, `start`, `end`, `is_range`), `Chain` (`units`, `start`, `end`), `Segments` (`path`, `alternative`, `impossible_hierarchy`, `invalid_roman`, `parts`, `chained_suffix`);
  - `LLMCitation` (`span`, `written_statute`, `written_provision`, `quoted_text`) and `ExtractionResult` (`citations`, `llm_failures`, `spans_without_llm`);
  - the `max_intervalo` keyword of the extraction became `max_range`, and the regex groups `letra`, `tipo` and `ano` became `letter`, `type` and `year`;
  - the LLM extractor's pydantic model uses English fields with aliases: the JSON keys stay in the prompt's Portuguese (`trecho`, `diploma_escrito`…).
  - Method: a script renames the field in the class and then fixes each use that mypy reports (on `src`, `avaliacao` and `tests`); keyword arguments passed through `**kw` were fixed by hand.
- Still in Portuguese, owned by later phases: the fields of the domain models (`Citation.inicio`, `trecho`, `diploma_escrito`…, phase 8b follow-up, with the `dados/` keys kept at the read/write boundary), `Config.max_intervalo` and `carregar_config`, and the validator's `extrator_llm` and `hoje` parameters (8d).
- Kept on purpose: the `MentionType` values, the regular expressions' patterns, the written forms and the log message "extração por LLM ignorada".
- Commits: the renames with the old contents, then the translation, so the review sees the diff of each file.
- Safety net:
  - 832 tests, ruff and mypy; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged;
  - a snapshot of the extraction (with and without a fake LLM extractor), the normalization, `write_id` on every base ID and the numeral functions over 30,748 texts (the evaluation sets, the questions, string literals of the tests and the text of every provision in the base) is identical on main and on the branch.

## Phase 8b, follow-up: domain fields in English (10/12/2026)

User decision (09/12/2026): fields and properties also go to English. The RN section 4 stays in Portuguese; CLAUDE.md now has a table "RN field → code field" so the rules stay traceable.

- Fields: `Statute` (`name`, `type`, `number`, `enacted_on`, `repealed`, `source`, `collected_on`, `source_hash`), `Provision` (`statute_id`, `parent_id`, `order`, `label`, `text`, `repealed_by`, `amended_by`, `last_amended_on`, `level`, `source_id`, `annotations`), `AmendmentBlock` (`statute_id`, `provision_id`, `source_id`, `text`), `Citation` (`start`, `end`, `span`, `type`, `written_statute`, `written_provision`, `quoted_text`, `extraction_method`, `quoted_text_start`, `quoted_text_end`), `Correction` (`new`, `reason`, `provision_id`) and `ValidationResult` (`citation`, `state`, `errors`, `provision_id`, `quoted_text_provision_id`, `correction`, `candidates`, `warnings`, `explanation`).
  - `data` became `enacted_on` and not `date`: a field named `date` would shadow the type in the class body.
- Boundary: `base/files.py` maps each field to the key of `dados/base/` (`STATUTE_KEYS`, `PROVISION_KEYS`, `BLOCK_KEYS`), used by the writers (`statute_to_dict`, `provision_to_dict`, `block_to_dict`) and by the SQLite repository; the readers (`statute_from_dict`, `provision_from_dict`, `block_from_dict`) read the Portuguese keys explicitly. A field without a key raises, so a new field cannot reach the files with an English key by accident.
- The API keeps its JSON fields: the serialization already built each response field by name.
- Still in Portuguese, owned by later phases: the evaluation's own types (`Caso`, `CitacaoOuro`), the ingestion report (`RelatorioIngestao`), the API schemas, the validator's own names and `Config`.
- Method: the mypy-driven field renamer of 8c, then a second loop driven by pytest's `AttributeError`/`TypeError` for the untyped test helpers.
- Tests (after the revisor-rn review): `tests/test_base_file_keys.py` reads every line of `dados/base/` and writes it back with the same keys and values (a reader that forgets a field fails), and checks that a field without a key is refused.
- Safety net: 836 tests, ruff and mypy; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged; the base rebuilt from main and from the branch (all 12 statutes) is byte-identical; `/api/base` and `/api/verificar` responses identical; OpenAPI unchanged.

## Phase 8d: `validator/` and `config.py` in English (10/12/2026)

- Modules (pure `git mv` in its own commit): `validador.py` → `validation.py`, `indice.py` → `index.py`, `aplicacao.py` → `corrections.py`, `comparacao.py` → `comparison.py`, `explicacoes.py` → `explanations.py`; `outcomes.py` and `t8.py` keep their names.
- Names: `Validator` (fields `index`, `lookup`, `config`, `search`; `check_text`, `validate_text`, `validate`), `BaseIndex` (`statutes`, `provisions`, `children`, `articles`, `blocks`, `nonstandard_structure`, `source_positions`, `structure_ancestors`, `base_date`; `find`, `find_in`, `full_text`, `in_force_along_line`, `first_not_in_force`, `neighbors`, `similar`…), `CheckedText` (`results`, `corrected_text`), `Similarity` (`ratio`, `start`, `end`), `claim_sentence`, `apply_corrections`, `apply_t8`, `unordered_segments`, `normalize_quoted`/`normalize_piece`/`normalize_official`, `count_words`, `explain`, `ERROR_NAMES`, `WARNING_NAMES`, `LIMIT`.
- Protocols: `NormLookup.exists(type, number, year)`, `ClaimSearch.search(sentence, statute_id)` and `T8Judge.judge(claim, provision_id, official_text)`, with their implementers (`base/lexml.py`, `HybridSearch.search`, `LLMJudge.judge`) and the test fakes. The judge's prompt keys (`afirmacao`, `dispositivo`, `texto_oficial`) and verdict keys (`veredito`, `falha`) are data and stay.
- `Reason` (was `Motivo`): members and values in English (`OUT_NORM`, `BLOCK_LOCK`, `LLM_CORRECTION`…); RN names stay in the members that carry them (`T1`…`T9`, `CONFERIDA`, `CONFERIDA_TEXT`, `T5_DIVERGENTE`). The values are internal, never serialized. The templates stay in Portuguese; only their placeholders changed (`{norm}`, `{statute}`, `{new}`, and the supplement keys `repealed_by`, `amended_by`, `recent`, `candidates`).
- `Config`: fields in English; `config.RN_NAMES` maps each field to its RN section 12 name, which also names the `IPSIS_*` variable, so the environment is unchanged. Two new tests: the map covers every field and matches the RN table exactly, and each variable sets only its own field.
- Left for later phases: attributes of other packages that only hold a validator (the API context field `ctx.validador`, 8f; uses through it, such as `ctx.validador.index`, are already renamed), the generator's own `IndiceBase` in `avaliacao/gerador/` (8g) and the Portuguese test names and locals (8h).
- Method: a token renamer (NAME tokens only, strings and comments untouched, with a clash report) over the validator package; the same renamer restricted to names imported from `ipsis.validator`/`ipsis.config` in the callers; the mypy-driven field renamer for attributes, methods and keywords; the pytest-driven one, plus manual fixes, for keywords passed through `**kw` helpers. The template strings were edited by hand, since the renamer skips strings.
- Safety net: 838 tests, ruff and mypy; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged; a new snapshot of `/api/verificar` over 3,131 texts (injected cases, test strings, a third of the base texts that mention an article), identical to main; base rebuilt from main and from the branch, byte-identical; API smoke identical; OpenAPI unchanged.
- Trap: a main worktree whose `dados/base` was rebuilt in an earlier phase answers with another `data_base`; reset it (`git checkout -- dados/base`) before taking a snapshot.

## Phase 8e: `ingestion/` in English (10/12/2026)

- Modules (pure `git mv` in its own commit): `arvore_normas.py` → `normas_tree.py`, `catalogo.py` → `catalog.py`, `coleta.py` → `collection.py`; `common.py`, `pipeline.py` and the `planalto_html/` modules already had English names.
- Names: `CATALOG`, `CatalogEntry` (`name`, `type`, `number`, `enacted_on`, `repealed`, `query_urn`, `adapter`, `source`, `planalto_url`, `planalto_start`, `metadata_url`), `Adapter.NORMAS_TREE`/`PLANALTO_HTML` (values `ARVORE_NORMAS`/`HTML_PLANALTO` kept), `FetchedSource` (`content`, `collected_on`), `LocalSource`, `download`, `read_local_source`, `ingest`, `IngestionWithErrors.report`, `ConversionResult` (`metadata`, `provisions`, `report`, `blocks`), `SourceMetadata`, `DivergentMetadata`, `convert_tree`, `check_metadata`, `clean_text`, `LEVELS`; Planalto: `convert_planalto`, `Annotation` (`verb`, `norm`, `text`, `norm_date`, `year`), `Label`, `Line`, `Restoration` (`annotation`, `year`, `prior_wording`), `LexmlDates`, and the closed tables `UNLABELED`, `LABEL_CORRECTIONS`, `ANNOTATION_CORRECTIONS`, `RESTORATIONS`.
  - `data` was renamed by context: `enacted_on` for the statute's date, `norm_date` for the amending norm's date.
- Ingestion report: `IngestionReport` fields in English; `common.REPORT_KEYS` maps each field to its key in `relatorio_ingestao.json`, and `report_to_dict` (used by the pipeline instead of `asdict`) refuses a field without a key. New `tests/test_ingestion_report.py`.
- CLI (user decision, 11/12/2026): the code's content is in English, so the `--help` description (the module docstring), the `help=` of each flag and the messages `__main__` prints to the terminal are now in English, and `--help` is not mixed. Kept as they were: the flag names (`--diploma`, `--todos`, `--usar-cache`, `--sem-rede-lexml`, via explicit argparse `dest`), because they are documented commands; and the strings written into `relatorio_ingestao.json` (refusal and error messages), because they are data and the base must stay byte-identical.
- Also kept: the regular expressions (group names included); the keys of the source API, the cache metadata and the Planalto manifest.
- Safety net: 843 tests, ruff and mypy; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged; base rebuilt from main and from the branch (all 12 statutes, `relatorio_ingestao.json` included), byte-identical; `gerar_recortes.py` regenerates the fixtures unchanged.

## Phase 8f: `api/` in English (11/12/2026)

- Modules (pure `git mv` plus import lines, in its own commit): `custo.py` → `cost.py`, `esquemas.py` → `schemas.py`, `limites.py` → `limits.py`, `reportes.py` → `report_store.py` (not `reports.py`, to stay apart from `routes/reports.py`), `textos.py` → `texts.py`.
- Names: `ApiContext` (`validator`, `environment`, `limit`, `reports`, `today`, `report_limit`, `assistant`, `cost`, `extractor`; `llm_available`), `create_app`, `create_default_app` (the uvicorn factory, also in CLAUDE.md, the README and `frontend/scripts/api-types.mjs`), `CostControl` (`available`, `record`, `month_spending`), `PerIPLimit` (`limit`, `register`), `ReportStore` (`save`, `list_all`), `Report`, `Action` (`ACCEPT`/`REPORT`, values `ACEITAR`/`REPORTAR`), and the text constants (`RESULTS_NOTICE`, `PRIVACY_NOTICE`, `STATE_LABELS`, `FORBIDDEN_WORDS`, `INVALID_INPUT`, `DAILY_LIMIT`, `ASK_DISABLED`…). Log messages in English ("API error", "Perguntar error").
- Schemas: English fields, the Portuguese JSON keys as pydantic aliases (`VerifyRequest.text` ↔ `texto`, `CitationOut.span` ↔ `trecho`…). Requests accept only the alias (an English key is refused, as before); responses are built by field name (`validate_by_name`) and serialized by alias (FastAPI for a `response_model`; `model_dump(by_alias=True)` in the SSE `resultado` event). mypy now loads the pydantic plugin so constructors are checked by field name. `tests/test_api_schemas.py` guards it.
- Unchanged on purpose: the routes, the JSON fields, the SSE event names and data fields, the status codes, the `IPSIS_*` variables, the SQLite table and column names of the cost and report stores (stored data), and the texts shown to the user (`texts.py`, in Portuguese).
- OpenAPI (user decision, 11/12/2026): the descriptions are developer documentation and follow the code into English, and the type names change with the classes. Each route passes its `operation_id` and `summary` explicitly, so they stay as before. Ignoring descriptions and type names, the OpenAPI diff between main and the branch is empty (checked on the generated schema and on the committed `frontend/openapi.json`). `npm run gen:api` regenerated `openapi.json` and `api.gen.ts`; `frontend/src/api.ts` keeps its exported names (the frontend is translated in 8i) and points them at the new schema names.
- Safety net: 857 backend tests, ruff and mypy; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged; frontend typecheck, 23 tests, build and `check:api`; an API snapshot of 3,167 records identical byte for byte on main and on the branch: `/api/verificar` over the 8d corpus plus error cases (422, 413, body too large), `/api/base`, `/api/reportes` (valid, refused and English-keyed bodies, plus the rows stored in SQLite) and `/api/perguntar` with the tests' fake LLM (correct answer, regeneration, failed regeneration, no ceiling, LLM error, long question, daily limit).

## Phase 8g: the evaluation package in English (11/12/2026)

- Package and modules (pure `git mv` plus import lines and paths, in its own commit): `avaliacao/` → `evaluation/`, `composicao.py` → `composition.py`, `modelo.py` → `model.py`, `rodar.py` → `run.py`, `linhas_de_base.py` → `baselines.py`, `gerador/` → `generator/` (`escrita.py` → `writing.py`, `trechos.py` → `passages.py`, `transformacoes.py` → `transformations.py`); `readme.py` and `t8.py` keep their names. `dados/` and `relatorios/` keep theirs too: they hold data, and their files are unchanged.
- The same commit moved the paths that name the package: the commands (`python -m evaluation.run`, `evaluation.generator`, `evaluation.baselines`, `evaluation.readme`, `evaluation.t8`), the CI, `.claude/` (permissions, revisor-rn, the `/proxima-etapa` skill), `.gitignore`, `pyproject.toml` (ruff's first-party list and mypy's files), `tests/test_layers.py`, `tests/test_privacy.py`, `frontend/scripts/capturas.cjs` and the README commands. The CI reads the reference `resumo.json` from `backend/evaluation/` and falls back to `backend/avaliacao/`, so this PR is still compared with main; the fallback can go once main has the new path.
- Names: `Case` (`id`, `source`, `text`, `citations`, `transformation`, `origin`, `evidence`; `correct`), `GoldCitation` (`start`, `end`, `span`, `quoted_text`, `correct_provision`, `state`, `errors`, `cited_provision`), `CaseSource`, `Transformation` (members `CORRECT`, `T5_LIGHT`, `T5_HEAVY`, `CORRECT_REPEATED_QUOTE`, `TRAP_AMBIGUOUS`, `TRAP_BLOCK`, `TRAP_SHORT`; RN names kept: `FORA_DA_BASE`, `T1`…`T9`), `NONEXISTENT`, `read_cases`, `write_cases`, `serialize`; `composition_problems`, `label_problems`; `Generator` (`generate`, `correct`, `out_of_base`, `t1`…`t9`, `trap_*`), `InsufficientGeneration`, `GeneratorIndex` (not `BaseIndex`, which is the validator's), `Traps`, `strong_normalize`, `light_normalize`, `unique_quote`, `Form` (`DESCENDING`, `COMMA`, `STATUTE_FIRST`), `write_citation`, `write_provision`, `write_t7`; `Counts`, `evaluate`, `summary`, `report_md`, `make_validator`; `BaselineRun`, `RunMeter`, `Measurement`, `Version` (`LLM_ALONE`, `RAG_WITHOUT_VALIDATOR`, `RAG_WITH_VALIDATOR`), `Question` (`id`, `statute`, `question`), `summarize`, `t8_sample`; `evaluate_t8`, `read_rows`; `numbers_block`, `update`.
- Data kept as it was, mapped where it is read or written: the keys of `injetados.jsonl` (`model.CASE_KEYS`, `GOLD_KEYS`; `case_to_dict` builds the dict from them instead of `asdict`) and of `perguntas.jsonl` (`baselines.QUESTION_KEYS`; an unknown key still fails); the enum values; the generator seed, frames and case IDs; the keys of `resumo.json`, `linhas_de_base.json`, the T8 sample rows and the T8 metrics; the T8 sample IDs, which used the enum member name and now use `SAMPLE_ID_TAGS` with the old Portuguese tags.
- Left in Portuguese on purpose: the Markdown reports (`relatorios/<date>.md`, the baselines and T8 reports), which are project documentation like the README; the README table rows; the LLM-alone prompt, like the other prompts.
- CLI, as decided in 8e: the module docstrings (the `--help` description), the `help=` of each flag and the terminal messages are in English; the flag names stay (`--casos`, `--saida`, `--comparar-com`, `--sem-gravar`, `--rede`, `--por-tipo`, `--sem-rede`, `--perguntas`, `--limite`, `--teto-usd`, `--rotulos`), through explicit argparse `dest`. The composition problems the generator prints are in English too.
- Tests: only what the rename forces (imports, attributes, keywords). The test file names (`test_avaliacao_*.py`) and their Portuguese locals and names are for 8h.
- Method: the token renamer over the package; for the tests, a variant that renames only names imported from `evaluation`, `.attr` uses and a fixed list of keywords; mypy and pytest for what was left. Docstrings, comments and the code that maps keys were rewritten by hand.
- Safety net: 857 tests, ruff and mypy; the generator rebuilds `injetados.jsonl` (and `consultas_lexml.json`) byte for byte; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged, and the Markdown report equal apart from the latency line and the set's path; a snapshot run on main and on the branch with the tests' fake LLM (six baseline scenarios: summaries, `linhas_de_base.json`, reports, T8 samples and spending; `evaluate_t8` and its reports; the 150 questions; the README block; serialization round trip; composition and label problems) is equal apart from the enum reprs and the messages translated on purpose.
- Trap: a local `t8_rotulos.jsonl` or `t8_amostra-*.jsonl`, outside git, stays in the old `backend/avaliacao/` folder after a checkout; move it to `backend/evaluation/` by hand.

## Phase 8h: the tests in English (12/12/2026)

- File names (own commit, references only): `test_validador*.py` → `test_validator*.py` (`aplicacao` → `corrections`, `busca` → `search`, `comparacao` → `comparison`, `conjunto` → `set`), `test_citacoes_*` → `test_citations_*` (`extracao`, `normalizacao`, `numeros`, `conjunto` → `extraction`, `normalization`, `numerals`, `set`), `test_ingestao_*` → `test_ingestion_*` (`arvore` → `tree`, `arvore_etapa2` → `tree_stage2`), `test_avaliacao_*` → `test_evaluation_*` (`conjunto`, `escrita`, `gerador`, `linhas_de_base` → `set`, `writing`, `generator`, `baselines`), `test_base_diplomas` → `test_base_statutes`, `test_base_lexml_datas` → `test_base_lexml_dates`, `test_apelidos` → `test_aliases`, `test_custo` → `test_cost`, `test_llm_provedores` → `test_llm_providers`, `test_rag_assistente` → `test_rag_assistant`, `test_rag_busca` → `test_rag_search`; `fixtures/gerar_recortes.py` → `fixtures/generate_excerpts.py`. `test_api_perguntar.py` keeps its name: it is named after the `/api/perguntar` route. The `recorte_<ID>.json` fixtures keep theirs: they are data.
- The same commit removed the CI fallback to `backend/avaliacao/relatorios/resumo.json` (main has `evaluation/` since 8g).
- Content: identifiers (shared fakes `FakeLookup`, `FakeLexmlLookup`, `FakeModel`, `FakeJudge`, `FakeExtractorLLM`, `FakeSearch`, `FakeRepo`, `FakeEmbedder`; the session fixture `base_index`; `cc_excerpt`, `RIGHT`/`WRONG`, `BASE_DIR`…), parametrize argument names, the 432 Portuguese test names (RN prefix kept: `test_rn402_3b_text_of_another_article_corrects_t3`), comments, docstrings and developer messages (skip reasons, errors raised by the fakes, the excerpt script's exit message). The pytest marker `fonte` is now `source`.
- Kept: test data (input sentences, the user-facing texts asserted, JSON keys of the API and of the source tree, canonical IDs, the made-up user secret of the RN-701 test, model and provider names) and every assertion. RN state names stay in test names as they are (`..._is_divergente`, `..._fora_da_base`). The stage memory notes (`etapa-*.md`) still cite some old test names: they are a historical record.
- Method: the token renamer with a reviewed map (a clash `fluxo` → `stream` with an inner `def stream` was caught by the tests and mapped to `fake_stream`), a positional token alignment against the previous commit to list every merged name (all were imports reordered by ruff or a local next to an attribute of the same English name), and a script that replaces comments and docstrings by file and line. String annotations are not tokens: `"_Fluxo"` was fixed by hand after ruff flagged it.
- Safety net: the same 889 collected tests, mapped one to one by the name map (only the automatic parameter IDs built from argument names changed); 857 passed, 32 skipped; ruff and mypy; generator byte-identical; evaluation 440/440, 75 corrections, 0 wrongful, `resumo.json` unchanged.

## Phase 8i: the frontend in English (13/12/2026)

- File names (own commit, imports and references only): `src/componentes/` → `src/components/` (`Perguntar` → `Ask`, `VerificarTexto` → `VerifyText`, `PainelResultado` → `ResultPanel`, `Detalhe` → `Detail`, `Resumo` → `Summary`, `Selo` → `Badge`, `TextoMarcado` → `MarkedText`, `TextoConferindo` → `CheckingText`), `estados.ts` → `states.ts`, `estilos.css` → `styles.css`, `historico.ts` → `history.ts`, `marcas.ts` → `marks.ts`, `textos.ts` → `texts.ts`, `src/testes/` → `src/test/` (`dados` → `fixtures`, `preparar` → `setup`, `marcas`/`perguntar`/`verificar` tests → `marks`/`ask`/`verify`), `scripts/capturas.cjs` → `scripts/screenshots.cjs`. The screenshot files in `docs/imagens/` keep their names: the README links them.
- Content: `api.ts` (`State`, `Citation`, `VerifyResponse`, `ApiError`, `fetchBase`, `verify`, `streamAnswer`, `report`, `AskEvent`, `parseSse`), `TEXTS` with English keys and the same Portuguese values, `VISUAL` (`label`, `icon`, `className`), `STATE_ORDER`, `HistoryItem` with `readHistory`/`saveToHistory`/`clearHistory`, `Mark`/`marks`/`groupState`/`countCharacters`/`toUtf16`, `formatDate`, the components and their props (`Swap` takes `replacement`, since `new` cannot be destructured), and the test names and locals.
- The DOM follows: CSS classes (`.marca` → `.mark`, `.selo` → `.badge`, `.resultado` → `.result`…), CSS custom properties (`--suave` → `--muted`…), element ids (`raiz` → `root`, `pergunta` → `question`, `texto` → `text`), `data-testid` (`data-base` → `base-date`, `resumo-X` → `summary-X`) and `data-estado` → `data-state`. The class suffixes keep the RN state names (`mark-conferida`, `badge-fora`). Nothing outside the frontend reads these names except `scripts/screenshots.cjs`, updated in the same commit.
- Kept: every text shown to the user, the JSON fields and the SSE event names and fields (the API contract), the `localStorage` key `ipsis.historico.v1` and the keys of the stored items (`data`, `pergunta`, `texto`, `resposta`), which `history.ts` maps to the English fields so the history a browser already has keeps working. A new test opens an item stored with those keys and checks that new items are written with them.
- Trap: a word-level rename of the tests also renamed object keys of the API (`estado`, `detalhe`) inside a request body and a fake response; the tests caught the first, a diff review the second. Object literals that stand for API data must be renamed by hand.
- Safety net: typecheck, 24 tests (23 plus the history one), build and `check:api:types`. A temporary test renders 16 states of the app with fake data (Verify text: start, over the limit, result, each citation, copied, reported, 429; Ask: start, mid-stream with "Conferindo…", final with regeneration, history, opened history item, cleared history) and its `innerHTML` before and after is identical once the class, id, testid and attribute map is applied. `scripts/screenshots.cjs` against the API serving the built frontend gives the same four PNGs, pixel for pixel, as main's script and build. (Two of the versioned PNGs in `docs/imagens/` already differ from what main renders today; that predates this phase.)
