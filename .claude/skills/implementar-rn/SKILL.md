---
name: implementar-rn
description: Implementa uma ou mais regras de negócio do Ipsis (IDs RN-xxx de docs/regras-de-negocio.md) com teste primeiro e rastreabilidade.
argument-hint: "RN-xxx [RN-yyy ...]"
disable-model-invocation: true
---

Implemente: $ARGUMENTS

1. **Leia a regra inteira** em `docs/regras-de-negocio.md`, mais as regras e parâmetros (seção 12) que ela cita. Repita para mim, em uma ou duas frases, o comportamento que vai implementar.
2. **Procure lacunas.** Se a regra estiver ambígua, incompleta ou em conflito com outra RN ou com o código existente, pare e pergunte. Não edite `docs/regras-de-negocio.md` sem pedido: a regra muda primeiro no documento, por decisão minha.
3. **Testes primeiro.** Um teste por comportamento da regra, nomeado `test_rnXXX_<passo>_<descricao>` (ex.: `test_rn402_3b_texto_citado_em_outro_artigo_corrige`). Cubra também o caminho de dúvida: exceção, empate ou dado faltante devem dar DIVERGENTE (RN-503), nunca CORRIGIDA ou CONFERIDA. Texto de lei vem da base por script (RN-806), nunca digitado. O validador usa versões falsas de `RepositorioBase` e `ConsultaNormas`.
4. **Implemente o mínimo** para os testes passarem, com docstring citando a RN e o passo. Nada de LLM decidindo estado (RN-401); nada de texto do usuário em disco ou log (RN-701); parâmetros só via `config.py`.
5. **Confira** com `uv run pytest`, `uv run ruff check .` e `uv run mypy src` em `backend/`. Se tocou `base/`, `citations/` ou `validator/`, rode a avaliação (quando existir) e peça uma revisão ao subagente `revisor-rn`.
6. **Resuma** o que foi implementado, quais testes cobrem cada passo da regra e o que ficou de fora.
