# Etapa 9 — README de portfólio

## Resultado

- `README.md` reescrito, em português e inglês (OBJ-7), com resumo de 1 minuto no topo (OBJ-2):
  - selos;
  - validador determinístico;
  - números da avaliação;
  - "o que esses números não provam";
  - linhas de base e T8 pendentes;
  - capturas;
  - como funciona;
  - decisões;
  - escopo;
  - como rodar.
- `backend/avaliacao/readme.py`:
  - gera as tabelas de números (pt e en) a partir de `relatorios/resumo.json`;
  - grava as tabelas entre `<!-- numeros:<lingua>:inicio -->` e `<!-- numeros:<lingua>:fim -->`;
  - comando: `uv run python -m avaliacao.readme`.
- `backend/tests/test_readme.py`:
  - a tabela bate com o resumo (rodar a avaliação sem regravar o README faz o teste falhar);
  - nenhuma sequência de 6 palavras do README está na base (RN-806).
- `docs/imagens/verificar-resultado.png` e `verificar-corrigida.png`.

## Decisões do usuário

- Escrever agora, sem esperar a rodada real das linhas de base: a seção ficou "pendente", com o comando.
- O escopo aparece como está: o projeto mira 10 diplomas e a base tem 4 (10.998 dispositivos).
- Com capturas de tela.

## Como as capturas foram feitas

- **Texto de exemplo:** concatenação dos casos `inj-correta-001`, `inj-t4-001`, `inj-t2-001` e `inj-fora_da_base-001` de `injetados.jsonl`, que vêm da base. Dão um caso de cada estado: Conferida, Corrigida (diploma trocado, achado pelo texto citado), Divergente e Fora da base.
- **Montagem:**
  1. `npm run build`;
  2. a API sobe com `IPSIS_LLM_PROVEDOR=Anthropic`, sem chave, só com regras;
  3. Playwright em 1280×900, `deviceScaleFactor` 2;
  4. recorte de `section.resultado` e de `article.detalhe`, este depois de clicar na segunda citação.
- O script não foi versionado. Para refazer as capturas, repita os passos acima.
- 04/12/2026: capturas refeitas com a base de 12 diplomas, mais a visão geral e o detalhe de uma Divergente. O script agora está em `frontend/scripts/capturas.cjs` (`node scripts/capturas.cjs`, com a API na porta 8000).

## Armadilhas

- A tabela não pode afirmar o que o resumo não garante. Por isso mostra "corretas/feitas" e não "todas para o ouro".
- O hook de formatação às vezes separa `avaliacao` e `ipsis` em blocos de import. Se acontecer, rode `ruff check --fix` dentro de `backend/`.
- `re.sub` com lambda num laço quebra o mypy (`Cannot infer type of lambda`), e a lambda sem default quebra o ruff (B023). Por isso a substituição é uma string com as barras escapadas.
- A latência publicada (0,2 ms / 3,7 ms) é por caso do conjunto, só com regras. Ela não responde ao UX-7 (tempo de resposta com LLM), que depende da rodada real.

## Pendências

- Pôr no README os números das linhas de base (RN-807) e do T8 (RN-408) quando rodarem.
- Atualizar a manchete quando houver respostas reais rotuladas (RN-802).
- Etapa 2b.
- RN-701 × RN-802 (ver etapa 8).
