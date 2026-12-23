---
name: proxima-etapa
description: Resumes the Ipsis implementation at the next step of the "Ordem de implementação" in CLAUDE.md, starting from `docs/STATUS.md`.
argument-hint: "[step number, optional]"
disable-model-invocation: true
---

Work on step $ARGUMENTS of the "Ordem de implementação" in CLAUDE.md. If no number was given, use the step that `docs/STATUS.md` names as next.

1. **Get your bearings.** Read `docs/STATUS.md` and the memory files of the previous steps in `docs/memoria/`, run `git log --oneline -15` and `git status`, and check what already exists in the code. If the written status does not match the code, say so before going on.
2. **Read the step's rules.** Open in `docs/regras-de-negocio.md` every RN the step cites and the ones they reference (for example, RN-402 depends on RN-305, RN-404, RN-405 and RN-406). If you need context on why a rule exists, see `docs/questoes-de-produto.md`.
3. **Present a short plan and wait for my ok.** List the RN the step covers, the modules and files you will create, the planned tests (named `test_rnXXX_...`) and any point where an RN is ambiguous, incomplete or in conflict. Ambiguous points become questions; do not invent rules.
4. **Implement in small slices, test first.** For each RN: write the test, watch it fail, implement, watch it pass. Docstrings cite the RN (`"""RN-402, step 3b."""`). Section 12 parameters come from `config.py`.
5. **Law text only from the base.** If a test needs legal text or a real article number, generate it by script from `dados/base/` (RN-806). If the base does not have the statute yet, run the ingestion or stop and say what is missing. Never type law text.
6. **Check.** Run `uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .` and `uv run mypy` in `backend/`. If you touched `base/`, `citations/` or `validator/`, also run `uv run python -m evaluation.run` and compare the wrongful-correction count with the previous run: it cannot go up.
7. **Review with the subagent.** If the step touched `base/`, `citations/` or `validator/`, ask the `revisor-rn` subagent for a review of the diff and resolve what it points out before finishing.
8. **Close the step.** Update `docs/STATUS.md` (at most 30 lines: what is on `main` and the next step, with no list of open PRs), write the step's detail in `docs/memoria/` and, if the real commands changed, the "Commands" section. Commit, push the branch and open the PR to `main` (owner's decision on 2026-12-19: commit without asking); only the owner merges.
9. **Record the step's memory.** Write `docs/memoria/etapa-N.md` with what needs to survive context compaction: decisions taken (and why), findings about the sources and the environment, implementation rules that are not in the RN, open items and pitfalls. Be concise and do not copy law text. Then suggest that I run `/compact` before the next step.
