# Working memory — Ipsis

Where the work stopped. Read it at the start of every session (the start hook shows it), update it at the end of each step of the plan and commit it: a cloud session loses whatever is not in the repository. The project's state is in `docs/STATUS.md`; the rules are in `CLAUDE.md` ("Working rules").

Updated on 2026-12-31.

## Current step

- The implementation order of `CLAUDE.md` is finished. The current track, from the owner's plan, is harder tests of citations and validation paths that need no owner decision and do not change the evaluation.
- Done on this track and merged: #60/#62, #67, #70 (#68, #69), #71, #75 (#72 to #74), #77 (RN-403) and #78 (RN-506).
- In progress: this file and the working rules in `CLAUDE.md` and `AGENTS.md` (owner request of 2026-12-31).

## Next step

1. Update `docs/STATUS.md` with the merges of 2026-12-31 (#77, #78), stacked on the PR that adds this file.
2. Then the next test gap, checked first against the tests on `main`. Candidates:
   - RN-404, second paragraph (only the deepest provision counts; its ancestors are not another match), on the real base: today only the synthetic base covers it.
   - RN-405: candidate order and the `MAX_CANDIDATOS` cap on the real base, in each DIVERGENTE path.
   - RN-501: no path outside the RN-402 CORRIGIDA steps produces CORRIGIDA.

## Open PRs and merge order

- PR_WORKFLOW (stack 1 of 2): working rules, this file, the start hook.
- PR_STATUS (stack 2 of 2): `docs/STATUS.md` with the merges of 2026-12-31.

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
