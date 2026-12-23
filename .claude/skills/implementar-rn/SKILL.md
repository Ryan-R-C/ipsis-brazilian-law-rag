---
name: implementar-rn
description: Implements one or more Ipsis business rules (IDs RN-xxx in docs/regras-de-negocio.md) test-first and with traceability.
argument-hint: "RN-xxx [RN-yyy ...]"
disable-model-invocation: true
---

Implement: $ARGUMENTS

1. **Read the whole rule** in `docs/regras-de-negocio.md`, plus the rules and parameters (section 12) it cites. Repeat to me, in one or two sentences, the behavior you will implement.
2. **Look for gaps.** If the rule is ambiguous, incomplete or in conflict with another RN or with the existing code, stop and ask. Do not edit `docs/regras-de-negocio.md` unless asked: the rule changes in the document first, by my decision.
3. **Tests first.** One test per behavior of the rule, named `test_rnXXX_<step>_<description>` (e.g. `test_rn402_3b_quoted_text_in_another_article_corrects`). Also cover the doubt path: an exception, a tie or missing data must give DIVERGENTE (RN-503), never CORRIGIDA or CONFERIDA. Law text comes from the base by script (RN-806), never typed. The validator uses fake versions of `BaseRepository` and `NormLookup`.
4. **Implement the minimum** for the tests to pass, with a docstring citing the RN and the step. No LLM deciding a state (RN-401); no user text on disk or in logs (RN-701); parameters only through `config.py`.
5. **Check** with `uv run pytest`, `uv run ruff check .` and `uv run mypy` in `backend/`. If you touched `base/`, `citations/` or `validator/`, run the evaluation (`uv run python -m evaluation.run`) and ask the `revisor-rn` subagent for a review.
6. **Summarize** what was implemented, which tests cover each step of the rule and what was left out.
