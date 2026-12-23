# Ipsis
![Ipsis pipeline: an LLM answer or pasted text goes through rule-based extraction and validation against the official law snapshot, and each citation is labeled verified, corrected, divergent or out of scope](docs/assets/cover.png)

**Toda citação, ipsis litteris.** · *Every citation, ipsis litteris.*

[Português](#português) · [English](#english)

## Português

### Em 1 minuto

LLMs inventam citações de lei: artigo que não existe, número trocado, trecho entre aspas que não está na lei. O Ipsis é um assistente com RAG sobre a legislação federal brasileira que **confere cada citação na base oficial antes de mostrar a resposta**. Cada citação recebe um selo:

- **Conferida**: o dispositivo existe, está vigente e, se há trecho entre aspas, ele bate com o texto oficial.
- **Corrigida**: a citação estava errada, e as regras acharam o dispositivo certo sem ambiguidade.
- **Divergente**: está errada, mas não há certeza sobre o dispositivo certo. Na dúvida, o Ipsis não corrige.
- **Fora da base**: a norma não está na base. Isso não é erro.

O mesmo validador confere textos colados de qualquer LLM (aba Verificar texto).

**O validador é determinístico.** Nenhum LLM decide se uma citação está certa: o estado sai de regras numeradas (`RN-xxx`) aplicadas à base oficial. Corrigir o que estava certo é tratado como o pior bug possível, e o CI barra qualquer mudança que aumente essas correções indevidas.

### Números da avaliação

<!-- numeros:pt:inicio -->
| Métrica | Valor |
| --- | --- |
| Citações no conjunto de teste | 440 |
| Estado e tipos de erro iguais ao rótulo-ouro | 440/440 |
| Recall da extração | 100.0% |
| Correções para o dispositivo do ouro / feitas | 75/75 |
| **Correções indevidas** | **0** |
| CORRIGIDA onde o ouro manda DIVERGENTE | 0 |
<!-- numeros:pt:fim -->

Por caso do conjunto, o validador leva 0,3 ms na mediana e 6,3 ms no p95, só com regras e sem LLM. O relatório completo, com precisão e recall por tipo de erro, está em [`backend/evaluation/relatorios/`](backend/evaluation/relatorios/). A avaliação roda no CI em todo PR (RN-808).

**O que esses números não provam.** O conjunto tem só erros injetados (RN-803), gerados por script a partir da mesma base: artigo inexistente, diploma trocado, número trocado, trecho alterado, artigo revogado, hierarquia impossível e citação incompleta. Há tantas citações certas quanto erradas, além de 60 armadilhas em que um validador "ansioso" corrigiria sem amparo. O 100% mede a coerência com a especificação, não o desempenho em respostas reais de LLMs. Esse número depende de respostas rotuladas à mão (RN-802), ainda por fazer.

### Linhas de base: pendente

A especificação (RN-807) compara, nas mesmas 150 perguntas (15 por diploma vigente), três versões: LLM sozinho, RAG sem validador e RAG com validador. O código, as perguntas e os testes estão prontos, mas a rodada chama o provedor e ainda não foi feita. A tabela entra aqui quando ela rodar:

```bash
cd backend && uv run python -m evaluation.baselines --teto-usd 2
```

O mesmo vale para o experimento T8 (RN-408), em que um LLM julga se o artigo conferido sustenta a afirmação. Ele só registra o veredito, nunca muda o selo, e precisa de uma amostra rotulada por alguém com leitura jurídica.

### Na tela

![Visão geral da página: aba Verificar texto com o texto colado, o resumo por estado e o detalhe de uma citação](docs/imagens/visao-geral.png)

![Resultado: um parágrafo com quatro citações marcadas como Conferida, Corrigida, Divergente e Fora da base](docs/imagens/verificar-resultado.png)

![Detalhe de uma citação corrigida: o diploma estava trocado (Código Penal em vez da CLT), e o trecho entre aspas identificou o dispositivo certo, com o texto oficial ao lado](docs/imagens/verificar-corrigida.png)

![Detalhe de uma citação divergente: o dispositivo não existe no diploma, e o validador mostra candidatos sem corrigir](docs/imagens/verificar-divergente.png)

O texto do exemplo vem do conjunto de teste (casos `inj-correta-001`, `inj-t4-001`, `inj-t2-001` e `inj-fora_da_base-001`), que é gerado a partir da base. As capturas saem de `frontend/scripts/screenshots.cjs`, com a API rodando só com regras (sem chave do provedor) e com os embeddings da busca ligados, que é o padrão; sem eles, os candidatos da citação divergente mudam.

### Como funciona

1. **Base oficial.** A ingestão lê cada diploma de uma fonte oficial (a API pública do normas.leg.br, com o histórico de versões de cada dispositivo, ou o texto compilado do Planalto) e grava um snapshot versionado em [`dados/base/`](dados/base/). Dispositivos revogados, vetados e com redação alterada ficam marcados.
2. **Extração.** Regras reconhecem as formas comuns de citar ("art. 5º, § 2º, da CF", "CC/2002, art. 10", apelidos como "Novo CPC"). O LLM só entra nas frases com indício de citação que as regras não reconheceram, e uma citação achada por ele nunca vira Corrigida.
3. **Validação.** Busca exata pelo ID canônico e depois os passos da RN-402, em ordem: existência, vigência, texto citado comparado com o oficial e procura do trecho em outros artigos. Uma correção só sai quando o caminho é único.
4. **Resposta.** No modo Perguntar, a busca é híbrida (BM25 + embeddings locais) sobre os artigos vigentes, a resposta chega em streaming e, se houver citação Divergente, a resposta é regenerada uma vez e fica a versão com menos divergências (RN-504). As explicações ao usuário vêm de templates, não de LLM.

### Decisões que valem a leitura

- **Especificação antes do código.** [`docs/regras-de-negocio.md`](docs/regras-de-negocio.md) tem as regras numeradas. Cada função e cada teste citam a sua (`test_rn402_3b_...`). Quando uma regra estava ambígua, ela mudou primeiro no documento.
- **Conjunto de teste antes do validador.** O gerador de erros veio na etapa 3; o validador, na 5.
- **Nenhum texto de lei digitado.** Testes, fixtures e exemplos são gerados da base, e um teste confere que nem este README nem as perguntas da avaliação copiam trechos da lei.
- **Privacidade.** O texto do usuário não vai para disco nem para log.
- **Custo.** O modo Perguntar desliga sozinho sem teto mensal e preço do modelo configurados.
- [`docs/questoes-de-produto.md`](docs/questoes-de-produto.md) explica os motivos; [`docs/memoria/`](docs/memoria/) registra o que aconteceu em cada etapa.

### Escopo atual

A base tem os 10 diplomas federais do projeto (CF, CC, CPC, CP, CPP, CLT, CDC, CTN, ECA e LGPD), cerca de 20 mil dispositivos, e mais o CPC/1973 e o CC/1916, revogados, que servem só para diagnosticar citação de diploma antigo (nunca dão Conferida). CF, CC, CPC e LGPD vêm da árvore com histórico de versões do normas.leg.br; os outros oito, do texto compilado do Planalto, guardado no repositório com o hash de cada arquivo, porque o Planalto não aceita conexão a partir da nuvem.

Fora de escopo: jurisprudência e súmulas, legislação estadual e municipal, texto na data dos fatos e login.

### Como rodar

Requisitos: Python 3.12 com [uv](https://docs.astral.sh/uv/) e Node 22.

```bash
cd backend && uv sync && uv run pytest
```

```bash
cd backend && uv run python -m evaluation.run
```

```bash
cd frontend && npm install && npm run build
```

```bash
cd backend && IPSIS_LLM_PROVEDOR=Anthropic uv run uvicorn --factory ipsis.api.main:create_default_app --no-access-log
```

Abra `http://localhost:8000`. Sem chave do provedor, a aba Verificar texto funciona só com regras. A aba Perguntar precisa da chave do provedor, do teto mensal e dos preços do modelo. Os provedores aceitos são Anthropic (`ANTHROPIC_API_KEY`), OpenAI (`OPENAI_API_KEY`) e Kimi, da Moonshot AI (`MOONSHOT_API_KEY`); as variáveis estão em [`.env.example`](.env.example).

Stack: Python 3.12, FastAPI, SQLite, BM25 + fastembed, SDKs da Anthropic e da OpenAI, este também para o Kimi (isolados em `ipsis.llm`), React + Vite + TypeScript, pytest, ruff, mypy e GitHub Actions.

## English

### In one minute

LLMs make up statute citations: articles that don't exist, wrong numbers, quoted text that isn't in the law. Ipsis is a RAG assistant for Brazilian federal law that **checks every citation against an official snapshot before showing the answer**, and labels it:

- **Verified** (*Conferida*): the provision exists, is in force, and any quoted text matches the official text.
- **Corrected** (*Corrigida*): the citation was wrong, and the rules found the right provision unambiguously.
- **Divergent** (*Divergente*): wrong, but there is no certainty about the right provision. When in doubt, Ipsis does not correct.
- **Out of scope** (*Fora da base*): the statute isn't in the snapshot. That is not an error.

The same validator checks text pasted from any LLM.

**The validator is deterministic.** No LLM decides whether a citation is right; the state comes from numbered rules applied to the official snapshot. Correcting something that was right is treated as the worst possible bug, and CI blocks any change that increases those wrongful corrections.

### Evaluation numbers

<!-- numeros:en:inicio -->
| Metric | Value |
| --- | --- |
| Citations in the test set | 440 |
| State and error types matching the gold label | 440/440 |
| Extraction recall | 100.0% |
| Corrections to the gold provision / made | 75/75 |
| **Wrongful corrections** | **0** |
| CORRECTED where gold says DIVERGENT | 0 |
<!-- numeros:en:fim -->

The validator takes 0.3 ms median and 6.3 ms p95 per test case, rules only and no LLM. The evaluation runs in CI on every PR.

**What these numbers do not prove.** The test set contains only injected errors, generated by script from the same snapshot, with as many correct citations as wrong ones and 60 traps where an "eager" validator would correct without grounds. 100% measures consistency with the specification, not performance on real LLM answers. That needs hand-labeled answers, which are still to be done.

**Pending:** the RN-807 baselines compare LLM alone, RAG without the validator and RAG with the validator on 150 questions (15 per code in force). The T8 experiment uses an LLM judge that only records whether the provision supports the claim and never changes the label. Both are implemented and tested, but they call the provider and have not been run yet.

### On screen

![Verify text tab: four citations marked Conferida (verified), Corrigida (corrected), Divergente (divergent) and Fora da base (outside the base)](docs/imagens/verificar-resultado.png)

![A corrected citation: the statute was swapped (Penal Code instead of the Labor Code), and the quoted text identified the right provision, shown next to the official text](docs/imagens/verificar-corrigida.png)

The interface is in Portuguese. The sample text comes from the test set, which is generated from the base.

### Scope

**Current scope:** the snapshot has all 10 federal codes and statutes the project targets, about 20,000 provisions, plus the repealed 1973 Civil Procedure Code and 1916 Civil Code, used only to diagnose citations of old law (they never yield Verified). Four come from the versioned tree of normas.leg.br; the other eight from the Planalto consolidated text, stored in the repository with each file's hash, since Planalto refuses connections from the cloud.

**LLM providers:** Anthropic, OpenAI and Kimi (Moonshot AI), chosen by `IPSIS_LLM_PROVEDOR`. The LLM only writes answers and extracts what the rules missed; it never decides a label.

The specification and the product decisions are written in Portuguese; see [How to run](#como-rodar) for commands.

## Licença · License

[MIT](LICENSE)
