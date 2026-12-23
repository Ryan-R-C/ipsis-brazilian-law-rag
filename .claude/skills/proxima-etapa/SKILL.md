---
name: proxima-etapa
description: Retoma a implementação do Ipsis na próxima etapa da "Ordem de implementação" do CLAUDE.md, a partir de `docs/ESTADO.md`.
argument-hint: "[número da etapa, opcional]"
disable-model-invocation: true
---

Trabalhe na etapa $ARGUMENTS da "Ordem de implementação" do CLAUDE.md. Se nenhum número foi passado, use a etapa que `docs/ESTADO.md` indica como próxima.

1. **Situe-se.** Leia `docs/ESTADO.md` e os documentos de memória das etapas anteriores em `docs/memoria/`, rode `git log --oneline -15` e `git status`, e confira o que já existe no código. Se o estado escrito não bater com o código, diga isso antes de continuar.
2. **Leia as regras da etapa.** Abra em `docs/regras-de-negocio.md` todas as RN citadas na etapa e as que elas referenciam (por exemplo, RN-402 depende de RN-305, RN-404, RN-405 e RN-406). Se precisar de contexto sobre o motivo de uma regra, consulte `docs/questoes-de-produto.md`.
3. **Apresente um plano curto e espere o meu ok.** Liste as RN que a etapa cobre, os módulos e arquivos que vai criar, os testes previstos (com os nomes no formato `test_rnXXX_...`) e qualquer ponto em que uma RN esteja ambígua, incompleta ou em conflito. Pontos ambíguos viram perguntas; não invente regra.
4. **Implemente em fatias pequenas, com teste primeiro.** Para cada RN: escreva o teste, veja-o falhar, implemente, veja-o passar. Docstrings citam a RN (`"""RN-402, passo 3b."""`). Parâmetros da seção 12 vêm de `config.py`.
5. **Texto de lei só da base.** Se um teste precisar de texto legal ou de número de artigo real, gere-o por script a partir de `dados/base/` (RN-806). Se a base ainda não tiver o diploma, rode a ingestão ou pare e diga o que falta. Nunca digite texto de lei.
6. **Confira.** Rode `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` e `uv run mypy src` em `backend/`. Se mexeu em `base/`, `citations/` ou `validator/`, rode também `uv run python -m evaluation.run` (quando já existir) e compare a contagem de correções indevidas com a rodada anterior: ela não pode subir.
7. **Revise com o subagente.** Se a etapa tocou `base/`, `citations/` ou `validator/`, peça ao subagente `revisor-rn` uma revisão do diff e resolva o que ele apontar antes de concluir.
8. **Feche a etapa.** Atualize `docs/ESTADO.md` (até 30 linhas: o que está na `main` e a próxima etapa, sem lista de PRs abertos) e escreva o detalhe da etapa em `docs/memoria/` e, se os comandos reais mudaram, a seção "Comandos". Faça o commit, suba o branch e abra o PR para `main` (decisão do dono em 19/12/2026: commit sem pedir); o merge é só do dono.
9. **Registre a memória da etapa.** Escreva `docs/memoria/etapa-N.md` com o que precisa sobreviver à compactação do contexto: decisões tomadas (e por quê), achados sobre as fontes e o ambiente, regras de implementação que não estão nas RN, pendências e armadilhas. Seja conciso e não copie texto de lei. Depois, sugira que eu rode `/compact` antes da próxima etapa.
