# CLAUDE.md — Ipsis

## O projeto

**Ipsis**: *toda citação, ipsis litteris.* Repositório `ipsis-brazilian-law-rag`; pacote Python `ipsis`.

Projeto de portfólio, sem usuários reais. Um assistente responde perguntas sobre 10 diplomas federais (CF, CC, CPC, CP, CPP, CLT, CDC, CTN, ECA e LGPD). Antes de mostrar a resposta, ele extrai cada citação de lei, confere na base oficial e marca a citação como **Conferida**, **Corrigida**, **Divergente** ou **Fora da base**. O mesmo validador também confere textos colados de qualquer LLM.

A manchete do portfólio é um número: quantas citações erradas o validador detecta e corrige **sem introduzir nenhum erro novo**.

- **Especificação:** `docs/regras-de-negocio.md`. As regras têm IDs `RN-xxx`; implemente exatamente o que está lá.
- **Decisões de produto:** `docs/questoes-de-produto.md` (contexto e motivos; se divergir das RN, valem as RN).

## Regras de ouro

1. **Nunca escreva texto de lei de memória.** Isso vale para código, testes, fixtures, prompts, comentários e docs. Todo texto legal vem da base (`dados/base/`), e as fixtures são geradas por script a partir dela (RN-806). Confira na base até os números de artigo usados em exemplos. O projeto existe porque LLMs inventam citações, e você também pode inventar.
2. **O validador é determinístico.** Nenhuma chamada a LLM decide o estado de uma citação (RN-401). O LLM só entra na geração da resposta (RAG), na extração do que as regras não reconheceram (RN-201) e no juiz T8 experimental (RN-408).
3. **Correção indevida é o pior bug.** Na dúvida, DIVERGENTE (RN-503). Só os passos da RN-402 podem produzir CORRIGIDA.
4. **FORA_DA_BASE não é erro** (RN-407).
5. **Texto de usuário não vai para disco nem para log** (RN-701).
6. **Regra muda primeiro no documento, depois no código.** Se uma RN estiver ambígua, incompleta ou em conflito com o código, pare e pergunte. Não invente regra e não edite `docs/regras-de-negocio.md` sem pedido.

## Stack (confirmada em 30/11/2026)

| Parte | Escolha |
| --- | --- |
| Linguagem | Python 3.12 |
| Pacotes e ambiente | uv |
| API | FastAPI |
| Base de dispositivos | SQLite, com busca exata por ID canônico (RN-303) |
| Busca do RAG | busca lexical (BM25) + índice vetorial local sobre os artigos (ex.: sqlite-vec ou Chroma) |
| LLM | provedor via API, acessado só por `llm/`: Anthropic, OpenAI ou Kimi (Moonshot AI, pela API compatível com a OpenAI); provedor e modelo definidos em variáveis de ambiente |
| Parsing das fontes | lxml / BeautifulSoup |
| Testes e qualidade | pytest, ruff (lint + format), mypy |
| Frontend | React + Vite + TypeScript, página única com as abas Perguntar e Verificar texto |

## Estrutura

```text
ipsis-brazilian-law-rag/
├── CLAUDE.md
├── .claude/                    # configuração do Claude Code (ver seção abaixo)
├── docs/
│   ├── regras-de-negocio.md    # especificação (RN-xxx)
│   └── questoes-de-produto.md  # decisões de produto e motivos
├── dados/base/                 # snapshot gerado pela ingestão; versionado; não editar à mão
├── backend/
│   ├── pyproject.toml
│   ├── src/ipsis/
│   │   ├── domain/             # Statute, Provision, Citation, ValidationResult, enums (RN seção 4)
│   │   ├── ingestion/          # coleta e parsing das fontes oficiais (RN-1xx)
│   │   ├── base/               # repositório SQLite, dicionário de apelidos (RN-110)
│   │   ├── citations/          # extração (RN-2xx) e normalização (RN-3xx)
│   │   ├── validator/          # validação (RN-4xx) e correção (RN-5xx), sem I/O direto
│   │   ├── rag/                # recuperação, geração e regeneração (RN-504)
│   │   ├── llm/                # único ponto de acesso a LLM
│   │   ├── api/                # FastAPI e limites de uso (RN-704)
│   │   ├── assembly.py         # raiz de composição: liga índice, validador, busca e LLM
│   │   ├── environment.py      # variáveis IPSIS_* que não são parâmetro das RN
│   │   ├── clock.py            # data no fuso do Brasil (RN-104, RN-706)
│   │   ├── official_sources.py # domínios oficiais (RN-104)
│   │   ├── privacy.py          # log de falha só com o tipo da exceção (RN-701)
│   │   └── config.py           # parâmetros da RN seção 12
│   ├── evaluation/             # avaliação (RN seção 11)
│   │   ├── dados/              # conjunto de teste com rótulo-ouro (RN-801)
│   │   ├── generator/          # erros injetados (RN-803)
│   │   ├── run.py              # métricas (RN-804)
│   │   ├── baselines.py        # linhas de base (RN-807)
│   │   └── relatorios/
│   └── tests/
└── frontend/
```

## Comandos

Os que ainda não existem estão marcados como *(previsto)*.

```bash
cd backend
uv sync
uv run pytest                                   # testes `source` pulam sem dados/cache/
uv run ruff check . && uv run ruff format --check . && uv run mypy   # mypy cobre src/ e evaluation/
uv run python -m ipsis.ingestion --diploma CC    # baixa a fonte e reconstrói um diploma
uv run python -m ipsis.ingestion --todos         # reconstrói a base inteira
uv run python -m ipsis.ingestion --diploma CC --usar-cache   # reconstrói sem baixar de novo
uv run python -m ipsis.ingestion --diploma CLT --sem-rede-lexml   # RN-107: só as datas guardadas do LexML (sem a flag, consulta o que falta)
uv run python -m ipsis.ingestion --diploma CP          # os 8 do Planalto (CP, CPP, CLT, CDC, CTN, ECA, CPC_1973, CC_1916) leem dados/fontes/planalto/, sem rede; --todos baixa de novo os 4 do normas.leg.br
uv run python tests/fixtures/generate_excerpts.py  # regenera os recortes de fixture (RN-806)
uv run python -m evaluation.generator            # regenera evaluation/dados/injetados.jsonl (RN-803); --sem-rede usa só as consultas guardadas ao LexML
uv run python -m evaluation.run                  # grava evaluation/relatorios/<data>.md e resumo.json (RN-804); --comparar-com <resumo.json> falha se as indevidas subirem (RN-808)
uv run python -m evaluation.readme              # depois de evaluation.run: regrava a tabela de números do README a partir do resumo.json (um teste falha se ficar defasada)
uv run python -m ipsis.rag                      # pré-calcula os embeddings do RAG em dados/cache/ (senão, a API calcula na primeira subida, ~1,5 min)
uv run python -m evaluation.baselines --teto-usd 2 --limite 5   # RN-807: as três versões nas perguntas; chama o provedor (fora do CI), exige preços e teto; grava a amostra do T8 para rotular
IPSIS_T8_EXPERIMENTAL=1 uv run python -m evaluation.t8   # RN-408: mede o juiz em evaluation/dados/t8_rotulos.jsonl (rotulado à mão, fora do git)
IPSIS_LLM_PROVEDOR=<nome> uv run uvicorn --factory ipsis.api.main:create_default_app --reload --no-access-log   # API na porta 8000 (RN-702: não sobe sem o provedor; RN-706: Perguntar e extração por LLM só com IPSIS_TETO_CUSTO_MENSAL_USD, preços e a chave do provedor: ANTHROPIC_API_KEY, OPENAI_API_KEY ou MOONSHOT_API_KEY; variáveis em .env.example)

cd ../frontend && npm install && npm run dev    # Vite, com /api apontando para a porta 8000
npm run typecheck && npm test && npm run build  # o build em frontend/dist é servido pela API em /
npm run gen:api                                 # regenera openapi.json e src/api.gen.ts a partir da API (check:api confere no CI)
```

## Convenções

- **Código em inglês** (decisão do usuário em 04/12/2026): identificadores, docstrings e comentários (`Provision`, `validate_citation()`, `CitationState.CONFERIDA`). O código em português é traduzido aos poucos, módulo a módulo, na fase da refatoração que o toca; até lá, o português que sobrar segue valendo. Use o glossário abaixo para o vocabulário jurídico.
- **Nomes iguais aos das RN, sem tradução.** Os estados (`CONFERIDA`, `CORRIGIDA`, `DIVERGENTE`, `FORA_DA_BASE`, `REFERENCIA_GENERICA`), os tipos de erro (`T1` a `T9`), os avisos (`VERIFICACAO_INCOMPLETA`, `ALTERACAO_RECENTE`…) e os IDs `RN-xxx` usam exatamente os nomes da especificação, que continua em português.
- **O que não muda com a tradução**, porque é contrato ou dado e a rede de proteção da refatoração exige igualdade:
  - os textos mostrados ao usuário, que continuam em português;
  - os IDs canônicos (`CC:art5.par1.inc2`);
  - os arquivos de `dados/` e de `evaluation/dados/`;
  - as chaves do `resumo.json` e as variáveis `IPSIS_*`;
  - os campos JSON da API. Traduzi-los exige mudar o frontend no mesmo PR, com decisão própria.
  - Isso vale para as chaves, não para o código: campos de dataclass, propriedades e parâmetros vão para o inglês (decisão do usuário em 09/12/2026), e a chave em português fica num mapeamento explícito onde o dado é lido ou gravado (ex.: alias do pydantic).
- **Documentação:** os documentos que já existem em português ficam em português e não são traduzidos: RN, questões de produto, memórias, README bilíngue e este arquivo. Os novos documentos, o corpo dos PRs e as mensagens de commit são escritos em inglês.
- **Validador sem I/O direto.** Ele recebe a citação e interfaces injetadas: `BaseRepository` e `NormLookup`, que consulta os metadados do LexML para T1. Nos testes, essas interfaces são substituídas por versões falsas.
- **Rastreabilidade.** A função que implementa uma regra cita o ID na docstring (`"""RN-402, step 3b."""`), e o teste também, no nome: `test_rn402_3b_quoted_text_in_another_article_corrects`. Os testes antigos, em português, mudam de nome quando o módulo deles for traduzido.
- **Parâmetros** (RN seção 12) vêm de `config.py` e de variáveis de ambiente, nunca fixos no código. Os campos de `Config` estão em inglês; a variável continua `IPSIS_<nome na RN>`, pelo mapeamento `config.RN_NAMES`.
- **Explicações ao usuário** vêm de templates, não de LLM (RN-608).
- **Segredos** ficam só em `.env`, fora do git.

## Padrões de código

Complementam as convenções acima. O que ainda não está no código está marcado como *(refatoração, fase N)*.

### Camadas

- **Dependências numa só direção:** `domain` ← `base` e `citations` ← `validator` ← `rag` ← `api`.
  - `ingestion` só escreve a base e não é importada pelo resto. Utilitários de que outros módulos precisam, como a data no fuso do Brasil, ficam em módulos neutros na raiz do pacote (`clock.py`, `official_sources.py`, `environment.py`). Um teste (`tests/test_layers.py`) barra import na direção errada.
  - Nada em `src/` importa de `api`. A `evaluation` não importa função privada (`_nome`) de nenhum módulo.
- **Montagem num só lugar.** Índice, validador, busca e clientes de LLM são ligados em `ipsis/assembly.py`, usado pela API, pela avaliação, pelas linhas de base e por `ipsis.rag`. Ninguém monta o validador à mão fora dela, salvo os testes.
- **Interfaces como `Protocol`:** `BaseRepository`, `NormLookup`, `ClaimSearch`, `T8Judge`, `TextModel` e `LLMCitationExtractor`. Quem usa recebe a interface no construtor, e os testes passam versões falsas, compartilhadas no `conftest.py`.
- **SDKs externos só no módulo dono:** Anthropic e OpenAI em `llm/`, importados sob demanda, e fastembed em `rag/`. Um provedor novo entra em `llm/providers.py`, com o nome, a variável da chave e os recursos da API.
- **Validador puro.**
  - Sem relógio: datas contam a partir da data da base.
  - Sem rede: a consulta é injetada.
  - Sem aleatoriedade.
  - Qualquer exceção vira DIVERGENTE (RN-503).
  - A ordem dos passos da RN-402 é a ordem do código: um método por passo, chamado na sequência da regra.

### Tipos e dados

- **Valores do domínio** são `@dataclass(frozen=True, slots=True)`. Uma mudança gera cópia com `dataclasses.replace`, nunca mutação.
- **Pydantic só nas bordas:** os esquemas da API (`api/schemas.py`, campos em inglês com alias do pydantic para as chaves JSON em português) e a validação estrita da saída do LLM. Uma saída fora do formato descarta o trecho (RN-208).
- **Tipos do frontend:** gerados do OpenAPI da API (`npm run gen:api` grava `frontend/openapi.json` e `src/api.gen.ts`); `frontend/src/api.ts` os reexporta. Mudou `api/schemas.py` ou uma rota, rode `gen:api` no mesmo commit; o CI confere.
- **Casos específicos de uma fonte** entram em tabelas fechadas e nomeadas, como `UNLABELED`, `LABEL_CORRECTIONS`, `ANNOTATION_CORRECTIONS` e `RESTORATIONS` (em `ingestion/planalto_html/tables.py`).
  - Cada entrada tem um comentário com a origem e a decisão.
  - O adaptador recusa o que não reconhece, e isso vira erro no relatório da ingestão. Nunca adivinhe.
- **Constantes que não são parâmetro das RN** ficam no topo do módulo, com um comentário do motivo. Os parâmetros das RN vêm de `config.py`.

### Erros, logs e privacidade (RN-701)

- **O log registra só o tipo da exceção** (`type(exc).__name__`), nunca a mensagem, `str(exc)` nem o traceback, porque eles podem conter texto do usuário. Isso vale por um helper único, `ipsis.privacy.log_failure`, com a mensagem sempre constante. `tests/test_privacy.py` varre `src/` e `evaluation/` e barra log de falha fora dele, `exc_info`/`stack_info` e `info`/`debug` com argumento que não seja constante ou contagem.
- **Respostas de erro da API** usam textos fixos de `api/texts.py` e não repetem a entrada.
- **Falha externa degrada, não derruba:**
  - LexML indisponível → `None` → VERIFICACAO_INCOMPLETA;
  - busca de candidatos falhou → sem candidatos;
  - sem embeddings → busca só lexical;
  - sem teto ou sem preço → só regras, com o Perguntar desligado (RN-706).

### Forma

- **Limites da ferramenta:** linha de até 100 colunas, ruff com as regras do `pyproject.toml` e mypy estrito em `src/` e `evaluation/`.
- **Funções curtas.** Uma função com complexidade acima de 15 é dividida. Quando a regra tem passos numerados, cada passo vira uma função ou um método com o número na docstring. O ruff barra isso (C901, máximo 15).
- **Módulo grande vira pacote** por responsabilidade, como o adaptador do Planalto (`ingestion/planalto_html/`: página, rótulos, anotações, metadados, tabelas, conversor e dispositivos).
- **Textos ao usuário** ficam em `api/texts.py`, `validator/explanations.py` e `frontend/src/texts.ts`, nunca espalhados pelo código.

### Testes

- O nome do teste cita a RN (`test_rnXXX_...`).
- Texto legal só vem dos recortes ou da base (RN-806).
- Testes sobre a base real usam o índice de escopo de sessão `base_index` do `conftest.py`, que nenhum teste pode alterar (o fixture confere no fim da sessão). As versões falsas compartilhadas (`FakeLookup`, `FakeLexmlLookup`) também ficam lá. Testes que dependem do cache da fonte são marcados com `source` e pulam sem ele.
- Cada bug corrigido ganha um teste que falhava antes.

### Glossário (português → inglês no código)

| Domínio | Código |
| --- | --- |
| diploma | `statute` |
| dispositivo | `provision` |
| artigo | `article` |
| parágrafo, parágrafo único | `paragraph`, `sole_paragraph` |
| inciso | `clause` |
| alínea | `subclause` |
| item | `item` |
| caput | `caput` |
| citação, texto citado | `citation`, `quoted_text` |
| validador, correção, candidato | `validator`, `correction`, `candidate` |
| base, ingestão, fonte | `base`, `ingestion`, `source` |
| vigente, revogado, vetado | `in_force`, `repealed`, `vetoed` |
| redação, alteração, anotação | `wording`, `amendment`, `annotation` |
| norma (lei, decreto-lei, LC) | `norm` |
| bloco de alteração | `amendment_block` |
| apelido | `alias` |

Os valores de enum gravados em dados, como `VIGENTE` e `ARTIGO`, continuam como estão; muda só o nome do membro, se for o caso.

### Campos da RN seção 4 → campos no código

A seção 4 das RN fica em português. No código, os campos estão em inglês; as chaves de `dados/base/` e da API continuam com o nome da RN, mapeadas em `base/files.py` (`STATUTE_KEYS`, `PROVISION_KEYS`, `BLOCK_KEYS`) e na serialização da API.

| Modelo na RN → no código | Campo na RN → campo no código |
| --- | --- |
| `Diploma` → `Statute` | `id` → `id`, `nome` → `name`, `tipo` → `type`, `numero` → `number`, `data` → `enacted_on`, `urn` → `urn`, `revogado` → `repealed`, `fonte` → `source`, `url` → `url`, `data_coleta` → `collected_on`; extra: `hash_fonte` → `source_hash` |
| `Dispositivo` → `Provision` | `id` → `id`, `diploma_id` → `statute_id`, `pai_id` → `parent_id`, `ordem` → `order`, `rotulo` → `label`, `texto` → `text`, `status` → `status`, `revogado_por` → `repealed_by`, `alterado_por` → `amended_by`, `data_ultima_alteracao` → `last_amended_on`; extras: `nivel` → `level`, `id_fonte` → `source_id`, `anotacoes` → `annotations` |
| `Citacao` → `Citation` | `inicio` → `start`, `fim` → `end`, `trecho` → `span`, `tipo` → `type`, `diploma_escrito` → `written_statute`, `dispositivo_escrito` → `written_provision`, `texto_citado` → `quoted_text`, `metodo_extracao` → `extraction_method`; extras: `inicio_texto_citado` → `quoted_text_start`, `fim_texto_citado` → `quoted_text_end` |
| `ResultadoValidacao` → `ValidationResult` | `citacao` → `citation`, `estado` → `state`, `erros` → `errors`, `dispositivo_id` → `provision_id`, `dispositivo_trecho_id` → `quoted_text_provision_id`, `correcao` → `correction`, `candidatos` → `candidates`, `avisos` → `warnings`, `explicacao` → `explanation`, `experimental_t8` → `experimental_t8` |
| `Correcao` → `Correction` | `original` → `original`, `novo` → `new`, `motivo` → `reason`, `dispositivo_id` → `provision_id` |
| bloco de alteração (RN-105 v1.4) → `AmendmentBlock` | `diploma_id` → `statute_id`, `dispositivo_id` → `provision_id`, `id_fonte` → `source_id`, `texto` → `text` |

Parâmetros da RN seção 12 → campos de `Config` (mapeados em `config.RN_NAMES`, que dá o nome da variável `IPSIS_*`): `INTERVALO_ATUALIZACAO_DIAS` → `update_interval_days`, `MAX_INTERVALO` → `max_range`, `MIN_PALAVRAS_TEXTO_CITADO` → `min_quoted_text_words`, `LIMIAR_SIMILARIDADE_T5` → `t5_similarity_threshold`, `MAX_CANDIDATOS` → `max_candidates`, `DIAS_ALTERACAO_RECENTE` → `recent_amendment_days`, `T8_EXPERIMENTAL` → `t8_experimental`, `MAX_REGENERACOES` → `max_regenerations`, `LIMITE_REQUISICOES_POR_IP_DIA` → `max_requests_per_ip_per_day`, `LIMITE_CARACTERES_ENTRADA` → `max_input_characters`, `TETO_CUSTO_MENSAL_USD` → `monthly_cost_cap_usd`, `MIN_CASOS_POR_TIPO` → `min_cases_per_type`, `LIMITE_CORRECAO_INDEVIDA` → `wrongful_correction_limit`.

Os valores dos enums (`ESPECIFICA`, `REGRA`, `VIGENTE`…) não mudam; os membros seguem a tabela da fase 8b (`CitationType.SPECIFIC`, `ExtractionMethod.RULE`, `ProvisionStatus.IN_FORCE`…).

## Ordem de implementação

1. Domínio e ingestão de um diploma (CC), com status de cada dispositivo (RN-101 a RN-110), e testes que comparam a estrutura com a fonte.
2. Ingestão dos outros diplomas e dos dois de diagnóstico (RN-102).
3. Gerador de erros injetados e primeiro conjunto de teste (RN-801 a RN-803). Isso vem **antes** do validador.
4. Extração e normalização (RN-2xx, RN-3xx).
5. Validador e correção (RN-4xx, RN-5xx), script de avaliação (RN-804) e CI (RN-808).
6. API e aba Verificar texto.
7. RAG, aba Perguntar e regeneração (RN-504).
8. Linhas de base (RN-807) e experimento T8 (RN-408).
9. README de portfólio com os números da avaliação.

## Refatoração (planejada em 04/12/2026)

**Nenhuma mudança de comportamento.**

- **Rede de proteção:**
  - os testes passam;
  - a avaliação fica igual: mesmo `resumo.json`, exceto as latências, e 0 correções indevidas;
  - a base reconstruída (`--usar-cache` nos 4 do normas.leg.br e as fontes locais nos 8 do Planalto) sai idêntica byte a byte.
- **Revisão:** fases que tocam `base/`, `citations/` ou `validator/` passam pelo revisor-rn.
- **Um PR por fase.**
- **Tradução para o inglês na mesma fase.** Cada fase traduz os módulos que toca, seguindo o glossário. A renomeação de pacotes (`dominio` → `domain`, `citacoes` → `citations`, `validador` → `validator`…) vai num commit separado dentro do PR, para a revisão ver a refatoração sem o ruído do rename, e atualiza no mesmo PR o `CLAUDE.md`, os caminhos em `.claude/` (permissões, hook, revisor-rn, skills) e o CI. Os nomes de teste mantêm o prefixo da RN, com o resto em inglês: `test_rn402_3b_quoted_text_in_another_article_corrects`.

Antes da onda de fases em paralelo, um PR só com a renomeação dos pacotes (`dominio` → `domain`, `ingestao` → `ingestion`, `citacoes` → `citations`, `validador` → `validator`; concluído em 04/12/2026). Os módulos dentro deles e o pacote `avaliacao` (hoje `evaluation`) mudam de nome na fase que os traduz.

1. **Camadas e montagem** *(concluída em 04/12/2026)*: `ipsis/assembly.py`; data no fuso do Brasil fora da ingestão; tipos comuns da ingestão em `ingestion/common.py` (então `ingestao/common.py`); cache do LexML em `base/lexml.py`; uma só contagem por estado; a ordem da RN-101 vem de `base/diplomas_rn.py`.
2. **API em módulos:** middlewares, serialização e rotas (`APIRouter`) em arquivos próprios; o detalhe de cada dispositivo montado uma vez por requisição.
3. **Validador:** helpers para FORA_DA_BASE incompleto e para o rebaixamento de CORRIGIDA a DIVERGENTE; a ordem dos passos não muda.
4. **Adaptador do Planalto em pacote** *(concluída em 04/12/2026)*: `ingestion/planalto_html/` com `page`, `labels`, `annotations`, `metadata`, `tables`, `converter` e `provisions`; quebra de `_sem_rotulo`, `_linha` e `_dispositivo`.
5. **Extração:** os passos de `_extrair_paragrafo` viram métodos.
6. **Testes e lint** *(concluída em 04/12/2026)*: índice de sessão; uma só `ConsultaFalsa`; helper de log da RN-701 com teste; C901 com máximo de 15.
7. **Frontend:** tipos gerados do OpenAPI; `Perguntar` com `useReducer` e um hook para o SSE.
8. **Tradução do que sobrar:** a avaliação *(concluída em 11/12/2026, fase 8g)*, os testes *(concluída em 12/12/2026, fase 8h)* e o código do frontend *(concluída em 13/12/2026, fase 8i)*.

Fora do plano: reescrever o `BaseIndex` (antes `IndiceBase`), tirar as tabelas fechadas do código e adotar um framework de LLM.

## Como trabalhar aqui

- Antes de mexer em `citations/` ou `validator/`, leia a seção correspondente das RN.
- Escreva o teste primeiro, citando a RN.
- Antes de dar uma tarefa por concluída, rode `pytest` e o lint. Se mexeu em `base/`, `citations/` ou `validator/`, rode também `evaluation.run`: a contagem de correções indevidas não pode subir.
- Se precisar de um exemplo de texto legal, consulte a base ou rode a ingestão. Não digite.
- Ao concluir uma etapa da ordem acima, atualize `docs/ESTADO.md` e escreva o detalhe em `docs/memoria/`.
- **Cada etapa vira um PR** para `main` (pedido do usuário em 04/12/2026), com o resumo da etapa, as RN cobertas, os números da avaliação e as decisões tomadas. Vale também para cada fase da refatoração e para mudanças avulsas, como os provedores de LLM.
  - Branch `claude/<assunto>` a partir da `main`.
  - Merge com commit de merge, só quando o usuário pedir.

## Claude Code neste repositório

- **`/proxima-etapa`** retoma a próxima etapa da "Ordem de implementação" a partir de `docs/ESTADO.md`.
- **`/implementar-rn RN-xxx`** implementa uma regra com teste primeiro.
- **Subagente `revisor-rn`**: use-o antes de dar por concluída qualquer mudança em `base/`, `citations/` ou `validator/`. Ele revisa o diff contra as RN sem ter escrito o código.
- **Permissões** (`.claude/settings.json`): editar `docs/regras-de-negocio.md`, `dados/base/` ou `backend/evaluation/dados/` sempre pede confirmação, porque a especificação muda só por decisão de produto, a base só pela ingestão e os rótulos-ouro só pela mão de uma pessoa. Ler `.env` é bloqueado.
- **Hook de início de sessão**: mostra `docs/ESTADO.md` e o estado do git.
- **Hook de formatação**: depois de cada edição em `.py` dentro de `backend/`, roda `ruff format` e `ruff check --fix` no arquivo e devolve os erros que sobrarem. Não faz nada enquanto `backend/pyproject.toml` não existir.

## Onde estamos

O estado do projeto fica em `docs/ESTADO.md` (até 30 linhas, em inglês como os documentos novos), que o hook de início de sessão mostra. Leia antes de qualquer tarefa e atualize no mesmo PR que muda o estado. O histórico que ficava aqui está em `docs/memoria/historico-estado.md`, e o detalhe de cada etapa e fase em `docs/memoria/`.

## Não faça

- Não dê uma etapa ou fase por concluída antes do merge do PR na `main` com o CI verde.
- Não escreva diário neste arquivo: data, números da avaliação e decisões de uma etapa vão para `docs/memoria/<etapa>.md`, e `docs/ESTADO.md` guarda só o estado de hoje.
- Não mude a avaliação, os rótulos-ouro (`backend/evaluation/dados/`) ou a base (`dados/base/`) para um teste passar.
- Não junte duas etapas, duas fases ou uma mudança avulsa no mesmo PR.
- Não chame um provedor de LLM real nem rode linhas de base e T8 sem pedido: custam dinheiro e dependem do teto de custo.

## Fora de escopo agora

Jurisprudência e súmulas, legislação estadual e municipal, texto na data dos fatos, login, relatório exportável e T8 visível ao usuário.

## Trama (plugin trama-agent)

Este repositório adotou a Trama em modo `ADOPTION` (`.trama/config.toml`). Com o plugin `trama-agent`, a skill de entrada `using-trama` entra no início de cada sessão, lê o estado e chama a skill da etapa.

- **Instalar:** ao confiar na pasta, o Claude Code oferece o plugin declarado em `.claude/settings.json`. À mão: `/plugin marketplace add Ryan-R-C/trama#trama-agent-v0.1.0` (o mesmo ref do `.claude/settings.json`; com outro, o Claude Code recusa) e `/plugin install trama-agent@trama`. As skills chamam `uv run trama`, então o CLI precisa estar no PATH: `uv tool install "git+https://github.com/Ryan-R-C/trama@trama-agent-v0.1.0#subdirectory=tools/trama"`, na mesma versão do plugin. Só funciona depois do merge dos PRs #29 e #30 do trama e da tag `trama-agent-v0.1.0`, que fixa a versão do plugin.
- **Portões:** só o dono digita `/trama-agent:approve spec docs/spec/02-rules.md` e `/trama-agent:approve plan <plano>`. Nenhuma sessão roda `trama approve` nem edita `.trama/approvals/`.
- **Fontes:** regras em `docs/regras-de-negocio.md`, `docs/questoes-de-produto.md`, indexadas com hash em `docs/spec/02-rules.md`. Plano: a seção "Ordem de implementação" do `CLAUDE.md`, com o estado em `docs/ESTADO.md`. Mudou uma regra? Atualize o hash no mesmo commit; isso reabre o portão da spec.
- **Plano:** quando a Trama chamar `trama-agent:plan`, converta só o próximo pedaço do plano do projeto em tarefas de `docs/plans/`. Não replaneje o projeto.
- **Implementar:** uma tarefa, ou um cartão em Approved ou In Progress, se implementa com `/proxima-etapa` para a próxima etapa, ou `/implementar-rn RN-xxx` quando o pedido citar uma RN. Não use `trama-agent:implement`, que gera esqueletos em Python no formato do scaffold da Trama.
- **Arquitetura:** o ADR `docs/adr/0001` aponta para as decisões que já existem; não chame `trama-agent:architecture` para redesenhar.
- **Sem o CLI:** se `uv run trama` falhar (CLI não instalado), siga este `CLAUDE.md` como antes e avise o dono. Não trate nenhum portão como aprovado.
- **Revisar:** o subagente `revisor-rn` antes de concluir qualquer mudança em base, citações ou validador; depois, `trama-agent:review <ID>` grava `docs/reviews/<ID>.md`.
