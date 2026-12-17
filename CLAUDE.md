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
uv run --env-file ../.env uvicorn --factory ipsis.api.main:create_default_app --reload --no-access-log   # API na porta 8000; o backend não lê o .env sozinho (sem ele, passe IPSIS_LLM_PROVEDOR=<nome> no ambiente) (RN-702: não sobe sem o provedor; RN-706: Perguntar e extração por LLM só com IPSIS_TETO_CUSTO_MENSAL_USD, preços e a chave do provedor: ANTHROPIC_API_KEY, OPENAI_API_KEY ou MOONSHOT_API_KEY; variáveis em .env.example)

cd ../frontend && npm install && npm run dev    # Vite, com /api apontando para a porta 8000
npm run typecheck && npm test && npm run build  # o build em frontend/dist é servido pela API em /
npm run gen:api                                 # regenera openapi.json e src/api.gen.ts a partir da API (check:api confere no CI)
```

## Convenções

- **Código em inglês** (decisão do usuário em 04/12/2026): identificadores, docstrings e comentários (`Provision`, `validate_citation()`, `CitationState.CONFERIDA`). A tradução terminou em 13/12/2026 (fases 8a a 8i): código novo já nasce em inglês. Use o glossário abaixo para o vocabulário jurídico.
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
2. **API em módulos** *(concluída em 04/12/2026)*: middlewares, serialização e rotas (`APIRouter`) em arquivos próprios; o detalhe de cada dispositivo montado uma vez por requisição.
3. **Validador** *(concluída em 04/12/2026)*: helpers para FORA_DA_BASE incompleto e para o rebaixamento de CORRIGIDA a DIVERGENTE; a ordem dos passos não muda.
4. **Adaptador do Planalto em pacote** *(concluída em 04/12/2026)*: `ingestion/planalto_html/` com `page`, `labels`, `annotations`, `metadata`, `tables`, `converter` e `provisions`; quebra de `_sem_rotulo`, `_linha` e `_dispositivo`.
5. **Extração** *(concluída em 04/12/2026)*: os passos de `_extrair_paragrafo` viram métodos.
6. **Testes e lint** *(concluída em 04/12/2026)*: índice de sessão; uma só `ConsultaFalsa`; helper de log da RN-701 com teste; C901 com máximo de 15.
7. **Frontend** *(concluída em 04/12/2026)*: tipos gerados do OpenAPI; `Perguntar` com `useReducer` e um hook para o SSE.
8. **Tradução do que sobrar:** a avaliação *(concluída em 11/12/2026, fase 8g)*, os testes *(concluída em 12/12/2026, fase 8h)* e o código do frontend *(concluída em 13/12/2026, fase 8i)*.

Fora do plano: reescrever o `BaseIndex` (antes `IndiceBase`), tirar as tabelas fechadas do código e adotar um framework de LLM.

## Como trabalhar aqui

- Antes de mexer em `citations/` ou `validator/`, leia a seção correspondente das RN.
- Escreva o teste primeiro, citando a RN.
- Antes de dar uma tarefa por concluída, rode `pytest` e o lint. Se mexeu em `base/`, `citations/` ou `validator/`, rode também `evaluation.run`: a contagem de correções indevidas não pode subir.
- Se precisar de um exemplo de texto legal, consulte a base ou rode a ingestão. Não digite.
- Ao concluir uma etapa da ordem acima, atualize "Estado atual".
- **Cada etapa vira um PR** para `main` (pedido do usuário em 04/12/2026), com o resumo da etapa, as RN cobertas, os números da avaliação e as decisões tomadas. Vale também para cada fase da refatoração e para mudanças avulsas, como os provedores de LLM.
  - Branch `claude/<assunto>` a partir da `main`.
  - Merge com commit de merge, só quando o usuário pedir.

## Claude Code neste repositório

- **Handoff:** `docs/handoff.md` (17/12/2026) explica como instalar e configurar a máquina local, como o dono trabalha, o que está pendente e as técnicas da rede de proteção da refatoração.
- **`/proxima-etapa`** retoma a próxima etapa da "Ordem de implementação" a partir do "Estado atual".
- **`/implementar-rn RN-xxx`** implementa uma regra com teste primeiro.
- **Subagente `revisor-rn`**: use-o antes de dar por concluída qualquer mudança em `base/`, `citations/` ou `validator/`. Ele revisa o diff contra as RN sem ter escrito o código.
- **Permissões** (`.claude/settings.json`): editar `docs/regras-de-negocio.md`, `dados/base/` ou `backend/evaluation/dados/` sempre pede confirmação, porque a especificação muda só por decisão de produto, a base só pela ingestão e os rótulos-ouro só pela mão de uma pessoa. Ler `.env` é bloqueado.
- **Hook de formatação**: depois de cada edição em `.py` dentro de `backend/`, roda `ruff format` e `ruff check --fix` no arquivo e devolve os erros que sobrarem. Não faz nada enquanto `backend/pyproject.toml` não existir.

## Estado atual

- 30/11/2026: decisões de produto e regras de negócio (v1.0) fechadas; stack confirmada; repositório criado com a documentação e a configuração do Claude Code.
- 01/12/2026: RN v1.1 e v1.2. **Etapa 1 concluída** (domínio e ingestão do CC). Detalhes, decisões e armadilhas em `docs/memoria/etapa-1.md`.
  - Fonte do CC: API pública do normas.leg.br (árvore com versões por dispositivo). O Planalto recusa conexão a partir da nuvem e o LexML exige verificação anti-robô.
  - Base: `dados/base/CC.jsonl` (3.922 dispositivos), `diplomas.json`, `relatorio_ingestao.json` (0 erros). O bruto fica em `dados/cache/` (fora do git).
  - O adaptador recusa o que as RN não definem, e o pipeline não grava a base com erro no relatório.
  - Perguntas abertas, que não bloqueiam: "alteração indireta" (só pontuação) conta como redação dada? Supressão de aplicabilidade mantém o dispositivo VIGENTE?
  - Próximo passo: etapa 2 (CPC, CF e LGPD pelo mesmo adaptador; os oito sem árvore exigem decidir a fonte, medindo antes o atraso da compilação da Câmara).
- 01/12/2026: RN v1.3 e v1.4. **Etapa 2a concluída** (CF, CPC e LGPD pela árvore do normas.leg.br). Detalhes em `docs/memoria/etapa-2.md`.
  - Base: CC 3.922, CF 2.705, CPC 3.914 e LGPD 457 dispositivos, 0 erros no relatório.
  - Casos novos tratados: deslocamento (CF, EC 80), MP repetida pela lei de conversão, veto rejeitado, retificação, supressão por emenda e bloco de alteração de outra norma (fora da base, guardado em `<ID>.blocos.jsonl`; na etapa 5 bloqueia correções, RN-402 v1.4). Tipo de versão desconhecido agora vira erro.
  - O LexML voltou a responder a partir da nuvem; o Planalto continua recusando conexão.
  - **Etapa 2b adiada** por decisão do usuário: CP, CPP, CLT, CDC, CTN, ECA, CPC/1973 e CC/1916 não têm árvore, e a compilação da Câmara está atrasada em relação à árvore onde dá para comparar. A RN-102 depende da 2b.
  - Próximo passo: etapa 3 (gerador de erros injetados e conjunto de teste, RN-801 a RN-803), com os quatro diplomas da base, ou a 2b, se a fonte for decidida antes.
- 01/12/2026: **Etapa 3 concluída** (gerador de erros injetados e primeiro conjunto de teste, RN-801 a RN-803). Detalhes em `docs/memoria/etapa-3.md`.
  - `backend/avaliacao/dados/injetados.jsonl`: 440 casos (220 corretos, 220 errados: 20 por tipo de T1 a T7 e T9, mais 60 armadilhas em que um validador "ansioso" corrigiria sem amparo na RN-406, na RN-404 ou no bloqueio por bloco), gerados da base com semente fixa e reproduzíveis sem rede.
  - T5 rotulado por construção (leve → CORRIGIDA, pesado → DIVERGENTE); a métrica de similaridade da etapa 5 tem de reproduzir esses rótulos.
  - O resolvedor de URN do LexML responde a partir da nuvem (a busca SRU não); serve ao T1, ao FORA_DA_BASE e, na etapa 5, à `ConsultaNormas`.
  - Pendentes: respostas reais de LLMs e peças sancionadas (RN-802, precisam de rotulagem humana); regenerar o conjunto depois da 2b.
  - Próximo passo: etapa 4 (extração e normalização, RN-2xx e RN-3xx).
- 01/12/2026: **Etapa 4 concluída** (extração e normalização, RN-201 a RN-208 e RN-301 a RN-305). Detalhes em `docs/memoria/etapa-4.md`.
  - `ipsis.citacoes`: `extrair_por_regra`/`extrair` (regras primeiro; LLM injetado por `ExtratorLLM`, só nas frases com indício não reconhecido) e `normalizar` → `CitacaoNormalizada` (diploma, norma por número, apelido desconhecido, ID canônico, RN-304/305).
  - Decisões do usuário: itens de lista/intervalo e aspas ambíguas ficam sem texto citado; lei sem ano só resolve se for única nas RN-101/102; parágrafo = quebra de linha; apelido solto precisa de maiúscula.
  - Ida e volta: todo dispositivo da base, nas três formas, volta ao mesmo ID; recall da extração no conjunto injetado = 100%.
  - Pendentes: cliente LLM real (etapa 7); recall em texto livre depende das respostas de LLM rotuladas (RN-802).
  - Próximo passo: etapa 5 (validador e correção, script de avaliação e CI). O validador canoniza `.cpt` (`base.ids.canonizar_id`).
- 02/12/2026: RN v1.5. **Etapa 5 concluída** (validador e correção, RN-401 a RN-407 e RN-501 a RN-506; avaliação RN-804/805; CI RN-808). Detalhes em `docs/memoria/etapa-5.md`.
  - `ipsis.validador`: `Validador(IndiceBase(repo), ConsultaNormas, Config)`, com os passos da RN-402 em ordem, o bloqueio por bloco e as explicações por template. `ConsultaNormasLexml` fica em `ipsis.base.lexml`.
  - RN v1.5 (decisões do usuário): diploma não ingerido vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA; 3a exige que o texto bata com a leitura alternativa; 5c exige o mínimo de palavras; métrica do T5 = M ÷ maior lado; hierarquia impossível com as duas leituras na base vira T7 DIVERGENTE, salvo se o texto citado decidir.
  - Avaliação: 440/440 iguais ao ouro, 75 correções e 0 indevidas. Isso mede a coerência com as RN, porque o conjunto vem do gerador. O CI compara o `portao_rn808` com o branch de destino.
  - Pendentes: aplicar as correções ao texto (etapa 6); regeneração e busca semântica nos candidatos (etapa 7); LexML para LC e DL; o "6º da CF" em lista mista vira genérica (extração).
  - Próximo passo: etapa 6 (API e aba Verificar texto).
- 02/12/2026: **Etapa 6 concluída** (API e aba Verificar texto; RN-502, RN-505, RN-601 a RN-605, RN-607, RN-701 a RN-704). Detalhes em `docs/memoria/etapa-6.md`.
  - `ipsis.api` (FastAPI): `/api/base`, `/api/verificar` (resumo, detalhe com texto oficial e candidatos, correção com posição, texto corrigido) e `/api/reportes` (RN-703, SQLite fora do git). Limite por IP e por dia em memória; nenhum texto em log nem em resposta de erro.
  - `validador.aplicacao.aplicar_correcoes`: o texto só muda nas correções; no T5, só o miolo das aspas. A `Citacao` guarda a posição do texto citado.
  - `frontend/` (React + Vite + TypeScript): aba Verificar texto; Perguntar desativada até a etapa 7. CI ganhou o job do frontend.
  - Decisões do usuário: o aviso da RN-702 usa `IPSIS_LLM_PROVEDOR` (a API não sobe sem ele); lista mista "arts. 5º, § 2º e 6º da CF" lê o número solto como artigo (o plural decide).
  - Pendentes: histórico no navegador (RN-705), teto de custo (RN-706) e streaming (RN-606) com o LLM na etapa 7; limite por IP é por processo.
  - Próximo passo: etapa 7 (RAG, aba Perguntar e regeneração, RN-504).
- 02/12/2026: **Etapa 7 concluída** (RAG, aba Perguntar e regeneração; RN-201 com LLM, RN-405, RN-504, RN-606, RN-705, RN-706). Detalhes em `docs/memoria/etapa-7.md`.
  - `ipsis.llm` (SDK da Anthropic, modelo e esforço no ambiente; `ExtratorPorLLM`), `ipsis.rag` (`BuscaHibrida`: BM25 + embeddings locais fastembed por RRF, sobre artigos vigentes; `Assistente` com eventos de streaming e regeneração) e `POST /api/perguntar` em SSE.
  - RN-706: sem teto ou sem preço do modelo, o Perguntar desliga e o Verificar texto roda só por regras. O gasto mensal fica num SQLite fora do git.
  - Decisões do usuário: citação extraída por LLM precisa ter os números no trecho e nunca vira CORRIGIDA (vira DIVERGENTE); RN-405 entra nos dois modos; histórico só do Perguntar.
  - Frontend: aba Perguntar com "Conferindo…", aviso de versão regenerada e histórico apagável.
  - Testes: 585 no backend, 23 no frontend. Avaliação: 440/440, 75 correções e 0 indevidas.
  - Pendentes: nenhuma chamada real ao provedor (sem chave na sessão); qualidade da busca não medida; limite por IP e teto por processo.
  - Próximo passo: etapa 8 (linhas de base, RN-807, e experimento T8, RN-408).

- 03/12/2026: **Etapa 8 implementada** (linhas de base, RN-807, e T8 experimental, RN-408), sem nenhuma rodada real (sem chave na sessão). Detalhes em `docs/memoria/etapa-8.md`.
  - `validador/t8.py` (`aplicar_t8`: só CONFERIDA, só com `T8_EXPERIMENTAL`; o veredito vai só para `experimental_t8`) e `llm/juiz.py` (`JuizPorLLM`). A API não chama o juiz nem expõe o campo.
  - `avaliacao/linhas_de_base.py`: LLM sozinho, RAG sem validador e RAG com validador em `avaliacao/dados/perguntas.jsonl` (60 perguntas sobre CC, CF, CPC e LGPD, ampliadas depois para 150 nos 10 diplomas vigentes, sem texto de lei, conferido por teste). O texto exibido é medido pelo próprio validador (circular; medida independente depende da RN-802). Teto obrigatório e preços exigidos.
  - `avaliacao/t8.py`: precisão, recall (INCERTO e falha sobre NAO_SUSTENTA contam como falso negativo), cobertura, latência e custo do juiz, só nas linhas rotuladas à mão.
  - Testes: 613 no backend. Avaliação: 440/440, 75 correções e 0 indevidas.
  - Pendentes: rodar as linhas de base e rotular a amostra do T8 (precisa de chave e de uma pessoa); RN-701 × RN-802: a amostra guarda frases geradas pelo LLM, por ora fora do git, e a exceção da avaliação ainda não está nas RN.
  - Próximo passo: etapa 9 (README de portfólio), de preferência depois de uma rodada real das linhas de base.
- 03/12/2026: **Etapa 9 concluída** (README de portfólio, bilíngue). Detalhes em `docs/memoria/etapa-9.md`.
  - `README.md`: resumo de 1 minuto, números da avaliação com a ressalva de que o conjunto só tem erros injetados, linhas de base e T8 marcados como pendentes, escopo real (4 de 10 diplomas), capturas em `docs/imagens/` e como rodar.
  - A tabela de números fica entre marcadores e sai de `avaliacao/readme.py`; `tests/test_readme.py` confere que ela bate com o `resumo.json` e que o README não copia texto da base (RN-806).
  - Testes: 617 no backend.
  - Pendentes: rodar as linhas de base e o T8 e pôr os números no README; RN-802 (respostas reais rotuladas); etapa 2b; RN-701 × RN-802.
  - Próximo passo: a ordem de implementação acabou. O que falta depende de chave do provedor, de rotulagem humana ou da decisão sobre a fonte da 2b.

- 03/12/2026: **Etapas 2b e 2c concluídas** (oito diplomas pelo HTML do Planalto; conjunto de teste regenerado). Detalhes em `docs/memoria/etapa-2b.md`.
  - Fonte: HTML compilado do Planalto, baixado pelo usuário no navegador e versionado em `dados/fontes/planalto/` com SHA-256 no manifesto. O adaptador `ingestao/planalto_html.py` lê cp1252 estrito com o `html.parser` (o lxml corta depois de `</html>`).
  - Base: CP 1.365, CPP 2.139, CLT 2.957, CDC 472, CTN 812, ECA 1.252, CPC/1973 3.209 e CC/1916 3.059 dispositivos, 0 erros. A RN-102 está atendida.
  - A revisão do revisor-rn achou três defeitos de leitura que geravam correção indevida (inciso "Il -", rótulo repetido sobrescrevendo, "Pena" no último inciso). Foram corrigidos, com tabelas fechadas para linhas sem rótulo e rótulos digitados errado. Sufixo duplo ("359-M-A") fica fora da base; os incisos da alínea a da CLT, art. 652, ficam como incisos do artigo. A segunda revisão mostrou que as duas decisões ainda deixavam estado errado na citação; o usuário decidiu na RN v1.6 (abaixo).
  - Decisões do usuário: a última ocorrência de um rótulo vale (o riscado é ignorado, salvo nos revogados); URN e data vêm do normas.leg.br, conferidos com a epígrafe; "Redação restabelecida pelo DL 8.987-A/1946" (CLT) é a redação original, por regra fechada em `planalto_html.RESTAURACOES`.
  - 2c: 440 casos sobre os 12 diplomas; o gerador passou a respeitar a RN-406 (só vigentes fora de diploma revogado contam como ambiguidade). Avaliação: 440/440, 75 correções e 0 indevidas. Testes: 727 no backend.
  - Pendentes: data pelo LexML quando a anotação só traz o ano; linhas sem rótulo (tabelas, fórmulas) ficam fora e são contadas; CPP arts. 194 e 611 ausentes da fonte; conferência humana por amostragem.
  - Próximo passo: o que falta depende de chave do provedor (linhas de base, T8) ou de rotulagem humana (RN-802).
- 03/12/2026: RN v1.6 e v1.7 (decisões do usuário sobre os casos da segunda e da terceira revisão). Detalhes em `docs/memoria/etapa-2b.md`.
  - Sufixo encadeado ("art. 359-M-A"): a extração não corta; a citação vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA.
  - Estrutura fora do padrão (CLT, art. 652, incisos da alínea a): listada no relatório da ingestão com a posição na fonte. RN v1.7: citá-los vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA, e nenhum passo corrige para eles nem para o artigo que os contém (DIVERGENTE).
  - Avaliação: 440/440, 75 correções e 0 indevidas.
- 03/12/2026: perguntas das linhas de base (RN-807) ampliadas para os 10 diplomas vigentes: 150, 15 por diploma, sem texto de lei (teste da RN-806). Detalhes em `docs/memoria/etapa-8.md`.
  - Próximo passo: rodar as linhas de base e o T8 (precisa de chave do provedor); RN-802 (rotulagem humana); pendências da 2b; casos em aberto da revisão da v1.7 (decisão de produto).
- 03/12/2026: RN-107 nos 8 diplomas do Planalto: a data da norma alteradora escrita só com o ano vem do resolvedor do LexML (respostas versionadas em `dados/fontes/lexml/datas_normas.json`), e as datas com "1º." ou sem o "de" passaram a ser lidas. Sem data: de 3.751 para 23 dispositivos. Detalhes em `docs/memoria/etapa-2b.md`.
  - Próximo passo: o mesmo da entrada anterior; da 2b restam os parágrafos de continuação do CC/1916 e do CPC/1973 e a conferência humana por amostragem.
- 04/12/2026: parágrafos de continuação do CC/1916 e do CPC/1973 (RN-105): a tabela fechada `SEM_ROTULO` vale também depois de ponto; 45 dispositivos ganharam o texto que faltava, e as notas de errata e as linhas entre incisos sem dono ficam fora, contadas. Detalhes em `docs/memoria/etapa-2b.md`.
  - Próximo passo: da 2b resta só a conferência humana por amostragem; o resto depende de chave do provedor (linhas de base, T8), de rotulagem humana (RN-802) ou de decisão de produto.
- 04/12/2026: parágrafo único renumerado (RN-106): o "Parágrafo único" que a página deixa sem riscar logo antes do "§ 1º" que o renumerou sai da base e vai ao relatório (CLT, art. 634; 8 do CPC/1973; CC/1916, art. 9º; o CTN, art. 205, com § 1º vetado, fica). Decisão do usuário: manter, endurecida (nos vigentes, exige "Renumerado" ou o mesmo texto; com o mesmo texto, o § 1º leva o histórico). Base: CLT 2.956, CPC/1973 3.201, CC/1916 3.058. Conjunto injetado regenerado; avaliação 440/440, 75 correções, 0 indevidas. Detalhes em `docs/memoria/etapa-2b.md`.
- 04/12/2026: **situação geral.** As 9 etapas estão concluídas e na `main`, em um PR por etapa (#3 a #13, merge com commit de merge). Testes: 789 no backend; avaliação 440/440, 75 correções e 0 indevidas.
  - Pendentes que dependem de outros: rodada real das linhas de base e do T8 (chave do provedor e rotulagem da amostra); RN-802 (respostas reais rotuladas); RN-701 × RN-802 (decisão nas RN); conferência humana da base por amostragem; casos em aberto da revisão da v1.7 (decisão de produto).
  - Sem dependência: issue #1 (mais casos de continuação nos testes da base).
- 04/12/2026: provedores de LLM OpenAI e Kimi (Moonshot AI), além da Anthropic, escolhidos por `IPSIS_LLM_PROVEDOR` (`llm/provedores.py`; `llm/compativel_openai.py` sobre o SDK da OpenAI). Fora da Anthropic, o modelo é obrigatório e o esforço só vai se definido; no Kimi, o JSON sai em modo objeto, e o extrator e o juiz validam a resposta. Nenhuma chamada real (sem chave na sessão). Testes: 806 no backend.
- 04/12/2026: **refatoração, fase 1 concluída** (camadas e montagem). Detalhes em `docs/memoria/refactoring.md`.
  - Novos, em inglês: `ipsis/assembly.py` (raiz de composição), `environment.py` (antes `api/ambiente.py`), `clock.py`, `official_sources.py`, `ingestao/common.py`; `count_by_state` e `RN_101_ORDER`. `tests/test_layers.py` barra dependência na direção errada.
  - Sem mudança de comportamento: avaliação igual (440/440, 75 correções, 0 indevidas) e base reconstruída idêntica byte a byte à do código anterior. Testes: 821 no backend.
  - Achado: a base versionada está defasada em metadados (data de coleta dos 4 diplomas do normas.leg.br e campos novos do relatório); os dispositivos estão iguais. Fica para um PR próprio.
- 04/12/2026: **refatoração, renomeação dos pacotes** (onda B): `ipsis.dominio` → `ipsis.domain`, `ipsis.ingestao` → `ipsis.ingestion`, `ipsis.citacoes` → `ipsis.citations`, `ipsis.validador` → `ipsis.validator`, com os imports, os comandos (`python -m ipsis.ingestion`) e os caminhos em `.claude/`. Só renomeação: os módulos internos, o pacote `avaliacao`, as chaves JSON e os dados não mudaram. Avaliação e base iguais.
- 04/12/2026: **refatoração, fase 2 concluída** (API em módulos: middlewares, serialização e rotas com `APIRouter`; detalhe de cada dispositivo montado uma vez por resposta). Esquema OpenAPI e respostas idênticos; avaliação igual. Detalhes em `docs/memoria/refactoring.md`.
- 04/12/2026: **refatoração, fase 7 concluída** (frontend: tipos gerados do OpenAPI com `npm run gen:api`, conferidos no CI; Perguntar com `useReducer` e o hook `useAskStream`). DOM igual ao anterior. Detalhes em `docs/memoria/refactoring.md`.
- 04/12/2026: **refatoração, fase 3 concluída** (validador: `validator/outcomes.py` com os helpers de FORA_DA_BASE incompleto e de rebaixamento a DIVERGENTE; um método por passo da RN-402, na ordem da regra). Resultados idênticos campo a campo; revisão do revisor-rn sem bloqueios. Detalhes em `docs/memoria/refactoring.md`.
- 04/12/2026: **refatoração, fase 5 concluída** (extração: os passos de `_extrair_paragrafo` viram métodos de `_ParagraphExtractor`, na mesma ordem). Saída idêntica em mais de 30 mil textos; revisão do revisor-rn sem bloqueios. Detalhes em `docs/memoria/refactoring.md`.
- 04/12/2026: **refatoração, fase 4 concluída** (adaptador do Planalto em pacote, `ingestion/planalto_html/`; nomes públicos reexportados pelo pacote). Base reconstruída idêntica byte a byte; revisão do revisor-rn sem bloqueios. Detalhes em `docs/memoria/refactoring.md`.
- 04/12/2026: **refatoração, fase 6 concluída** (testes e lint): `ipsis/privacy.py` (`log_failure`, RN-701) com teste que barra log direto de falha; índice da base de escopo de sessão no `conftest.py`; uma só `ConsultaFalsa`; C901 com máximo de 15 no ruff. Mensagens de log, avaliação e `resumo.json` iguais. Detalhes em `docs/memoria/refactoring.md`.
- 05/12/2026: **refatoração, fase 8a concluída** (tradução de `llm/` e `rag/`): módulos `llm/client.py`, `providers.py`, `openai_compatible.py`, `extractor.py`, `judge.py`, `rag/assistant.py` e `search.py`, com classes, funções e atributos em inglês (`TextModel`, `AnthropicClient`, `Prices`, `Usage`, `LLMExtractor`, `LLMJudge`, `Assistant`, `HybridSearch`). Ficam iguais os prompts, os nomes de evento e campos do SSE e os métodos dos protocolos ainda em português (`extrair`, `julgar`, `buscar`). Avaliação igual (440/440, 75 correções, 0 indevidas); OpenAPI igual. Testes: 832 no backend. Detalhes em `docs/memoria/refactoring.md`.
- 05/12/2026: **refatoração, fase 8b concluída** (tradução de `domain/` e `base/`): `Statute`, `Provision`, `Citation`, `ValidationResult`, `AmendmentBlock`, `Correction`; enums `StatuteType`, `ProvisionStatus` (`IN_FORCE`…), `ProvisionLevel`, `CitationType`, `ExtractionMethod`, `CitationState`, `ErrorType`, `ValidationWarning`; módulos `base/aliases.py`, `files.py`, `rn_statutes.py`, `repository.py` (`BaseRepository`, `SqliteRepository`) e as classes do LexML. Ficam iguais os campos das dataclasses (chaves de `dados/base/`), os valores dos enums e os membros com nome das RN (estados, T1–T9, avisos). Base reconstruída idêntica byte a byte; avaliação igual (440/440, 75 correções, 0 indevidas); respostas da API idênticas. No OpenAPI mudam só os nomes de tipo dos quatro enums. Detalhes em `docs/memoria/refactoring.md`.
- 05/12/2026: **refatoração, fase 8c concluída** (tradução de `citations/`): módulos `statutes.py`, `provisions.py`, `writing.py`, `extraction.py`, `normalization.py`, `numerals.py` e `text.py`, com `extract_by_rule`, `extract_citations`, `normalize_citation`, `NormalizedCitation`, `LLMCitationExtractor` (método `extract`), `ProvisionReader`, `StatuteReader`, `write_id` e afins. Decisão do usuário (09/12/2026): campos e propriedades também vão para o inglês (`NormalizedCitation.citation`, `statute_id`, `path`, `provision_id`…; `LLMCitation.span`); as chaves gravadas em `dados/` e as da API ficam iguais, mapeadas na leitura e na escrita. Ficam para as próximas fases os campos do domínio (`Citation.inicio`…) e os parâmetros do validador. Ficam iguais as expressões regulares e as mensagens de log. Saída da extração e da normalização idêntica em mais de 30 mil textos; avaliação igual (440/440, 75 correções, 0 indevidas). Testes: 832 no backend. Detalhes em `docs/memoria/refactoring.md`.
- 10/12/2026: **refatoração, fase 8b, complemento: campos do domínio em inglês** (`Statute.name`, `Provision.statute_id`, `text`, `order`…, `Citation.start`, `span`, `quoted_text`…, `ValidationResult.state`, `errors`, `correction`…). As chaves de `dados/base/` continuam as da RN, mapeadas em `base/files.py` (`STATUTE_KEYS`, `PROVISION_KEYS`, `BLOCK_KEYS`); as da API também não mudam. Nova tabela "Campos da RN seção 4 → campos no código" no glossário. Base reconstruída idêntica byte a byte; avaliação igual (440/440, 75 correções, 0 indevidas); respostas da API idênticas; OpenAPI igual. Testes: 836 no backend (novos: ida e volta de toda a base pelas chaves da RN e recusa de campo sem chave). Detalhes em `docs/memoria/refactoring.md`.
- 10/12/2026: **refatoração, fase 8d concluída** (tradução de `validator/` e de `config.py`): módulos `validation.py`, `index.py`, `corrections.py`, `comparison.py` e `explanations.py`; `Validator` (`index`, `lookup`, `search`; `check_text`, `validate_text`, `validate`), `BaseIndex`, `CheckedText`, `NormLookup.exists`, `ClaimSearch.search`, `T8Judge.judge`, `apply_t8`, `apply_corrections`, `Reason`, `explain`, `load_config`. Os campos de `Config` foram para o inglês, e as variáveis `IPSIS_*` continuam com os nomes da RN seção 12 (`config.RN_NAMES`, conferido por teste contra a tabela da RN). Ficam iguais os templates e os textos ao usuário. Saída do `/api/verificar` idêntica em 3.131 textos; base reconstruída idêntica byte a byte; avaliação igual (440/440, 75 correções, 0 indevidas); OpenAPI igual. Testes: 838 no backend. Detalhes em `docs/memoria/refactoring.md`.
- 10/12/2026: **refatoração, fase 8e concluída** (tradução de `ingestion/`): módulos `normas_tree.py`, `catalog.py` e `collection.py`; `CATALOG`, `CatalogEntry`, `ingest`, `download`, `convert_tree`, `convert_planalto`, `IngestionReport` e as tabelas fechadas `UNLABELED`, `LABEL_CORRECTIONS`, `ANNOTATION_CORRECTIONS` e `RESTORATIONS`. As chaves de `relatorio_ingestao.json` continuam as mesmas, mapeadas em `ingestion/common.py` (`REPORT_KEYS`); a ajuda (`--help`) e as mensagens que o comando imprime no terminal foram para o inglês (decisão do usuário em 11/12/2026); ficam iguais os nomes das flags, as mensagens gravadas no relatório e as chaves do cache e do manifesto. Base reconstruída idêntica byte a byte; avaliação igual (440/440, 75 correções, 0 indevidas). Testes: 843 no backend. Detalhes em `docs/memoria/refactoring.md`.
- 11/12/2026: **refatoração, fase 8f concluída** (tradução de `api/`): módulos `cost.py`, `schemas.py`, `limits.py`, `report_store.py` e `texts.py`; `ApiContext`, `create_app`, `create_default_app` (a fábrica do uvicorn), `CostControl`, `PerIPLimit`, `ReportStore`, `VerifyRequest`, `VerifyResponse`, `CitationOut` e afins. Os campos dos esquemas estão em inglês, com as chaves JSON em português como alias do pydantic (o mypy usa o plugin do pydantic). Ficam iguais as rotas, os campos JSON, os eventos e campos do SSE, os códigos de status, as variáveis `IPSIS_*`, as tabelas SQLite e os textos ao usuário. Decisão do usuário (11/12/2026): as descrições do OpenAPI são documentação de desenvolvedor e foram para o inglês com o código; ignorando descrições e nomes de tipo, o OpenAPI é igual ao da `main`. Respostas da API idênticas em 3.167 registros (verificar, base, reportes e perguntar com o LLM falso); avaliação igual (440/440, 75 correções, 0 indevidas). Testes: 857 no backend, 23 no frontend. Detalhes em `docs/memoria/refactoring.md`.
- 11/12/2026: **refatoração, fase 8g concluída** (tradução da avaliação): o pacote `avaliacao` virou `evaluation`, com `composition.py`, `model.py`, `run.py`, `baselines.py` e `generator/` (`writing.py`, `passages.py`, `transformations.py`); `readme.py` e `t8.py` mantêm o nome. Nomes em inglês (`Case`, `GoldCitation`, `Transformation`, `Generator`, `GeneratorIndex`, `evaluate`, `summary`, `make_validator`, `BaselineRun`, `RunMeter`, `Question`, `evaluate_t8`…), com a ajuda e as mensagens do terminal em inglês, como na 8e. Os comandos seguem o pacote (`python -m evaluation.run`…); as flags não mudam. Ficam iguais os dados: as chaves de `injetados.jsonl` e de `perguntas.jsonl` (mapeadas em `model.CASE_KEYS`, `GOLD_KEYS` e `baselines.QUESTION_KEYS`), os valores dos enums, a semente, as chaves do `resumo.json`, do `linhas_de_base.json` e da amostra do T8 (os IDs da amostra mantêm a versão em português), os relatórios em Markdown, as linhas da tabela do README e o prompt do LLM sozinho. `dados/` e `relatorios/` não mudaram de nome; o CI lê o `resumo.json` de referência também do caminho antigo enquanto o destino não tiver `evaluation/`. O gerador refaz `injetados.jsonl` idêntico byte a byte; avaliação igual (440/440, 75 correções, 0 indevidas); linhas de base, T8, README e composição com saída igual à da `main` num retrato com o LLM falso. Testes: 857 no backend. Detalhes em `docs/memoria/refactoring.md`.
- 12/12/2026: **refatoração, fase 8h concluída** (tradução dos testes): os módulos de `tests/` ganharam nomes em inglês (`test_validator.py`, `test_citations_extraction.py`, `test_ingestion_tree.py`…; `fixtures/generate_excerpts.py`), assim como os identificadores, os nomes dos testes (com o prefixo da RN: `test_rn402_3b_text_of_another_article_corrects_t3`), os comentários, as docstrings e as mensagens de desenvolvedor (motivos de skip, erros dos falsos). Os falsos compartilhados são `FakeLookup`, `FakeLexmlLookup` e o fixture `base_index`; o marcador `fonte` virou `source`. Ficam iguais os dados dos testes (frases de entrada, textos ao usuário conferidos, chaves JSON, IDs canônicos), os arquivos `recorte_<ID>.json` e todas as asserções. O CI deixou de ler o `resumo.json` de referência do caminho antigo `backend/avaliacao/`. Os mesmos 889 testes, um a um; gerador idêntico byte a byte; avaliação igual (440/440, 75 correções, 0 indevidas). Testes: 857 no backend. Detalhes em `docs/memoria/refactoring.md`.
- 13/12/2026: **refatoração, fase 8i concluída** (tradução do frontend; com ela, a tradução do código acabou): arquivos em inglês (`src/components/` com `Ask`, `VerifyText`, `ResultPanel`, `Detail`, `Summary`, `Badge`, `MarkedText` e `CheckingText`; `states.ts`, `styles.css`, `history.ts`, `marks.ts`, `texts.ts`; `src/test/`; `scripts/screenshots.cjs`), assim como os nomes exportados (`fetchBase`, `verify`, `streamAnswer`, `report`, `parseSse`, `VerifyResponse`, `TEXTS` com chaves em inglês…), as props, as classes e variáveis CSS, os ids, os `data-testid` e o atributo `data-state` (antes `data-estado`); os sufixos de classe seguem os nomes dos estados da RN. Ficam iguais os textos ao usuário, os campos JSON e os eventos do SSE, a chave do `localStorage` e as chaves dos itens do histórico (mapeadas em `history.ts`; um teste novo abre um item gravado pela versão anterior). DOM igual ao da `main` em 16 retratos, a menos do mapa de nomes; as capturas do README saem idênticas pixel a pixel. Testes: 24 no frontend. Detalhes em `docs/memoria/refactoring.md`.
- 17/12/2026: **handoff para o Claude Code local** (`docs/handoff.md`): instalação (uv, Python 3.12, Node 22, `python3` no PATH para o hook), `.env` passado com `uv run --env-file ../.env` (o backend não carrega o `.env` sozinho), preferências de trabalho, pendências e técnicas da rede de proteção. A refatoração está concluída e toda a base de código está em inglês. Na `main` (`99c9269`): 857 testes no backend (32 pulados sem `dados/cache/`), 24 no frontend; avaliação 440/440, 75 correções e 0 indevidas.

## Fora de escopo agora

Jurisprudência e súmulas, legislação estadual e municipal, texto na data dos fatos, login, relatório exportável e T8 visível ao usuário.
