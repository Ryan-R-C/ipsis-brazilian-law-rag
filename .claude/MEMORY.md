# Working memory — Ipsis

Where the work stopped. Read it at the start of every session (the start hook shows it), update it at the end of each step of the plan and commit it: a cloud session loses whatever is not in the repository. The project's state is in `docs/STATUS.md`; the rules are in `CLAUDE.md` ("Working rules").

Updated on 2027-01-01.

## Current step

- The implementation order of `CLAUDE.md` is finished. The current track, from the owner's plan, is harder tests of citations and validation paths that need no owner decision and do not change the evaluation.
- Done on this track and merged: #60/#62, #67, #70 (#68, #69), #71, #75 (#72 to #74), #77 (RN-403), #78 (RN-506) and #79 (working rules and this file).
- Open, waiting for the owner's merge: `docs/STATUS.md` for 2026-12-31 (#80), the RN-404 real-base tests (#81), the RN-405 real-base tests (#82), the RN-501 guard (#83), and the tests for mutants that survived the whole suite in the validator (#84), in extraction and normalization (#85), in corrections, explanations and the API (#86), in privacy, limits and the cost cap (#87), and in the evaluation (#88); the fix of the RN-804 wrongful-rate denominator (#89); the tests for mutants that survived in ingestion (#90); and two ingestion fixes the RN settles: LexML asked before a same-year tie is refused (#91, RN-107), and `--todos` going on after a statute whose source stops it (#92, RN-103); and the tests for frontend mutants that survived `npm test` (#93).

## Next step

1. Next, stacked on #93. Seven mutant sweeps are done: #84 (validator, 15 of 53 survived), #85 (extraction, 34 of 50), #86 (corrections and API, 17 of 28), #87 (privacy, limits and cost cap, 25 of 36), #88 (evaluation, 33 of 51), #90 (ingestion and base, 58 of 121) and #93 (frontend, 42 of 52, the most uncovered). Fixes the RN settled: #89 (RN-804 denominator), #91 (RN-107) and #92 (RN-103). Every area now has a sweep; what is left mostly needs the owner's decisions listed below. Candidates without one: the article-caput listing in both directions (RN-106, see #90), checked against the RN text first.

## Open PRs and merge order

#79 merged on 2026-12-31.

1. #80 (stack 2 of 15): `docs/STATUS.md` with the merges of 2026-12-31. Base `main`.
2. #81 (stack 3 of 15): RN-404 tests on the real base. Base: #80's branch.
3. #82 (stack 4 of 15): RN-405 tests on the real base. Base: #81's branch.
4. #83 (stack 5 of 15): RN-501 guard. Base: #82's branch.
5. #84 (stack 6 of 15): tests for the RN-402 mutants that survived the suite. Base: #83's branch.
6. #85 (stack 7 of 15): the same for extraction and normalization. Base: #84's branch.
7. #86 (stack 8 of 15): the same for corrections, explanations and the API. Base: #85's branch.
8. #87 (stack 9 of 15): the same for privacy, limits and the cost cap. Base: #86's branch.
9. #88 (stack 10 of 15): the same for the evaluation. Base: #87's branch.
10. #89 (stack 11 of 15): the RN-804 wrongful-rate denominator counts every CORRIGIDA. Base: #88's branch.
11. #90 (stack 12 of 15): tests for the ingestion and base mutants that survived the suite. Base: #89's branch.
12. #91 (stack 13 of 15): RN-107, LexML asked before a same-year tie is refused. Base: #90's branch.
13. #92 (stack 14 of 15): RN-103, `--todos` goes on after a statute whose source stops it. Base: #91's branch.
14. #93 (stack 15 of 15): tests for the frontend mutants that survived `npm test`. Base: #92's branch.

After each merge, the next PR's base goes to `main` at once.

## Owner decisions in force

- Stacked PRs, merge order in each description; never merge; present only with CI green and no conflict.
- Automatic head-branch deletion is off: right after each merge, change the next PR's base to `main`.
- If a PR lands in an old stack branch, open a rescue PR to `main` from that branch's tip.
- Orchestrator with planner, implementer (one git worktree per task) and reviewer agents; push before each review.
- Code, docs, commits and PRs in English; talk with him in Portuguese; images with English text.
- No real LLM provider calls, no new installs without his OK, no tags, force pushes or repository-settings changes.

## Waiting for the owner

- Provider key and the labeling of the sample, for the real baselines and T8 (RN-807, RN-408).
- RN-802 (real labeled answers), the RN-701 × RN-802 decision, and the human review of the base by sampling.
- The decisions raised by the December tests, listed in `docs/STATUS.md` ("Next step").
- Raised on 2026-12-31: a range above `MAX_INTERVALO` validates only its ends with no warning that the middle went unchecked (#77); a T2 result has no `dispositivo_id`, not written in the RN (#77); RN-608 against RN-506: the 200-character cut takes from the end, where the notice is, with a margin of 10 characters today (#78).
- Raised by #81 (RN-404, not settled by the RN): A, a quote in an article's own text and in its clause, where the code counts the article for RN-406 (DIVERGENTE); B, whether the caput of the cited clause's article counts as "another provision" in 5b; C, which descendant `dispositivo_trecho_id` points to when the quote is in several; D, quotes that cross a provision boundary.
- Raised by #82 (RN-405, not settled by the RN or in conflict with the code): whether `MAX_CANDIDATOS` also cuts the candidates that RN-406, RN-402 1e, the amendment-block lock and the two readings require (today it does: a tie of 13 shows 3); steps 1b, 2 and 4 show no candidates; the similarity band scores only a preselection of 20, so it can miss the highest similarity, even in the cited statute; similarity over every statute, repealed ones included, and over own text, not full text; whether a quote too short for 3b and 5b enters that band; the neighbors' order, and the article left out of the neighbors of a missing provision inside it; the search and the neighbors do not drop provisions out of force.
- Raised by #83 (RN-501 guard): A1, whether "vigente" covers provisions of repealed statutes (stored as VIGENTE) and whether a match there ties with one in force (3c suggests not); A2, whether ancestors count for "vigente"; A3, whether the `original` of T3, T4 and T7 is the whole span; A4, whose `alterado_por` counts in 5c; A5, matching by character or by word; A6, what "nenhum outro dispositivo bate" covers in 5c; "§ I" with a sole paragraph; step 4 on the provision's own status or its line; the `_step_3a` docstring does not cite the two-readings rule.
- Raised by #84 (RN-402 mutant sweep): whose `revogado_por` the step 4 explanation gives when the repeal comes from an ancestor; a quote that normalizes to nothing gives CONFERIDA, as if there were no quote; whether an amendment exactly `DIAS_ALTERACAO_RECENTE` days before the base date counts, or one after it; which occurrence `dispositivo_trecho_id` points to when there are several in 5a; which provision 5c reports when the quote is in a descendant.
- Raised by #85 (extraction and normalization sweep), the first one a risk of wrongful correction already on `main`:
  - with two quotes after a citation, the first one is taken. When the first matches another provision and the second the cited one, the result is a T3 CORRIGIDA towards the first (RN-206 does not cover several quotes);
  - "Código Civil anterior/revogado" (the code treats them like "antigo"), and old years outside the RN-110 table;
  - forms outside the RN-202 table: "inc.", "al.", "par.", "5o", "Del";
  - "inciso II dos arts. 1º e 3º" applied to each article;
  - a hint only inside quotes;
  - anaphora ("desta Constituição", "CF, art. 5º desta Lei");
  - "Cf." with a capital read as the CF;
  - a range with a suffixed end;
  - a statute name as an RN-201 hint;
  - a quote ending in "?" or "!" followed by lowercase;
  - Unicode line separators in RN-204.
- Raised by #86 (corrections, explanations and API sweep):
  - the provision's status in the RN-602 detail (a repealed one shown as "vigente" would pass every test);
  - the names of the warnings, which the RN does not give;
  - an explanation of exactly 200 characters;
  - an invented norm with LexML down is FORA_DA_BASE (step 1c), so Perguntar does not regenerate;
  - whether RN-503 covers normalization;
  - the evaluation measures `validate_text`, not `check_text`, so the demotions of `apply_corrections` are invisible to it.
- Raised by #87 (privacy, limits and cost cap sweep):
  - the raw body limit read chunk by chunk is only in docstrings and `etapa-6.md`, and is untested;
  - whether LLM extraction may run after the cap is reached in the middle of a Perguntar answer (two sentences of `etapa-7.md` can be read as conflicting);
  - whether RN-704 "caracteres" are code points or graphemes;
  - whether the RN-706 month is the calendar month.
- Raised by #88 (evaluation sweep):
  - whether a CORRIGIDA on a citation with no gold label is wrongful: the code counts it, though RN-804 names only the two gold cases. #89 put it in the denominator ("total de CORRIGIDA"); if the formula should cover only labeled citations, it leaves both. `correcoes.precisao` still divides by the labeled CORRIGIDA only, so with such citations it no longer equals `corretas / total`;
  - the RN-808 gate also counts a CORRIGIDA where the gold is DIVERGENTE (from `etapa-5.md`), and it counts a wrong target there twice;
  - `estado_certo` and `casos_errados` are not RN-804 metrics;
  - the denominator of "taxa de acerto das correções" (the report uses expected, the README made);
  - a FORA_DA_BASE gold case with LexML inconclusive;
  - whether RN-802 counts cases or citations.
- Raised by #90 (ingestion sweep):
  - a numbered item under a paragraph or an article is dropped silently and counted as `sem_rotulo`; RN-105 keeps an unrepresentable hierarchy at the nearest level RN-303 accepts and lists it, but whether a loose number is a provision or a table line is open;
  - an article and its caput with different status are listed only when the article is not in force (RN-106 says "status diferentes"), and which status wins when the caput is not in force;
  - a veto and a repeal on the same provision (in the Planalto adapter, a VETADO provision with a repeal annotation gets `revogado_por`);
  - two repeal annotations: the code takes the last by position, not by date;
  - the two-digit year pivot (30) differs from RN-205 (current year mod 100) for 27 to 30;
  - an impossible date also drops the year, so LexML is not asked;
  - the restoration of the CLT art. 532 compares only the year, though the table records the DL 8.987-A dates.
- Raised by #91 and #92 (ingestion fixes):
  - two different amending norms with the same full date: the code takes the first annotation (RN-107 does not say which is "a mais recente"); with a date still missing after LexML, the adapter refuses, and what the fields would hold is not written;
  - whether the repeal path (`revogado_por`, RN-106) should also ask LexML before refusing a same-year tie;
  - whether a network failure or a corrupt source file in one statute should also stop only that statute under `--todos`;
  - whether a statute stopped under `--todos` should be recorded in `relatorio_ingestao.json`, which today keeps that statute's previous clean report (a contract change).
- Raised by #93 (frontend sweep):
  - whether the warnings (VERIFICACAO_INCOMPLETA, ALTERACAO_RECENTE…) appear in the RN-602 detail, which does not list them;
  - a span shared by citations in different states shows the most severe one (`etapa-6.md`), not written in the RN;
  - keyboard access to the RN-602 detail (the RN says mouse or click);
  - the "regenerating" message during RN-504 regeneration is not required by the RN;
  - the 20-item history cap (RN-705 says only that the history stays in the browser and can be erased), and Copy offered with no correction (RN-505);
  - the detail cuts the official text at `MAX_DETAIL_LINES`, which RN-602 does not foresee.
