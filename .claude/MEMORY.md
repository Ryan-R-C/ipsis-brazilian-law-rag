# Working memory — Ipsis

Where the work stopped. Read it at the start of every session (the start hook shows it), update it at the end of each step of the plan and commit it: a cloud session loses whatever is not in the repository. The project's state is in `docs/STATUS.md`; the rules are in `CLAUDE.md` ("Working rules").

Updated on 2026-12-31.

## Current step

- The implementation order of `CLAUDE.md` is finished. The current track, from the owner's plan, is harder tests of citations and validation paths that need no owner decision and do not change the evaluation.
- Done on this track and merged: #60/#62, #67, #70 (#68, #69), #71, #75 (#72 to #74), #77 (RN-403) and #78 (RN-506).
- Open, waiting for the owner's merge: the working rules and this file (#79), `docs/STATUS.md` for 2026-12-31 (#80), and the RN-404 real-base tests (#81).

## Next step

1. The next test gap, checked first against the tests on `main`, stacked on #81. Candidates:
   - RN-405: candidate order and the `MAX_CANDIDATOS` cap on the real base, in each DIVERGENTE path.
   - RN-501: no path outside the RN-402 CORRIGIDA steps produces CORRIGIDA.

## Open PRs and merge order

1. #79 (stack 1 of 3): working rules, this file, the start hook. Base `main`.
2. #80 (stack 2 of 3): `docs/STATUS.md` with the merges of 2026-12-31. Base: #79's branch.
3. #81 (stack 3 of 3): RN-404 tests on the real base. Base: #80's branch.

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
