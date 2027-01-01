# Working memory — Ipsis

Where the work stopped. Read it at the start of every session (the start hook shows it), update it at the end of each step of the plan and commit it: a cloud session loses whatever is not in the repository. The project's state is in `docs/STATUS.md`; the rules are in `CLAUDE.md` ("Working rules").

Updated on 2027-01-01.

## Current step

- The implementation order of `CLAUDE.md` is finished. The current track, from the owner's plan, is harder tests of citations and validation paths that need no owner decision and do not change the evaluation.
- Done on this track and merged: #60/#62, #67, #70 (#68, #69), #71, #75 (#72 to #74), #77 (RN-403), #78 (RN-506) and #79 (working rules and this file).
- Open, waiting for the owner's merge: `docs/STATUS.md` for 2026-12-31 (#80), the RN-404 real-base tests (#81), the RN-405 real-base tests (#82), the RN-501 guard (#83) and the tests for mutants that survived the whole suite (#84).

## Next step

1. The next test gap, checked first against the tests on `main`, stacked on #84. The RN-402 mutant sweep is done (#84: 53 mutants, 15 survived). A sweep of the same kind over extraction and normalization (RN-2xx, RN-3xx) is the natural next one.

## Open PRs and merge order

#79 merged on 2026-12-31.

1. #80 (stack 2 of 6): `docs/STATUS.md` with the merges of 2026-12-31. Base `main`.
2. #81 (stack 3 of 6): RN-404 tests on the real base. Base: #80's branch.
3. #82 (stack 4 of 6): RN-405 tests on the real base. Base: #81's branch.
4. #83 (stack 5 of 6): RN-501 guard. Base: #82's branch.
5. #84 (stack 6 of 6): tests for the RN-402 mutants that survived the suite. Base: #83's branch.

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
