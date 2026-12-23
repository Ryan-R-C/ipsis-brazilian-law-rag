# Ipsis state

Updated on 2026-12-22. At most 30 lines; the history lives in `docs/memoria/`.

## On main

- All 9 steps of the "Implementation order" in CLAUDE.md are done, one PR each (#3 to #13).
- The refactoring is done (phases 1 to 8i, through 2026-12-13): all the code is in English.
- Evaluation: 440/440, 75 corrections and 0 wrongful corrections.

Open PRs and the test count are not kept here, because they change with every merge: check GitHub and run the tests.

## Next step

The implementation order is finished. What is left depends on others:

- the real run of the baselines and of T8 (provider key and labeling of the sample);
- RN-802 (real labeled answers) and the RN-701 × RN-802 decision in the RN;
- human review of the base by sampling, and the open cases from the v1.7 review.

## Trama

- Adopted on 2026-12-18 (PR #44, `trama-agent` plugin). Once the tag `trama-agent-v0.1.0` exists in trama, the owner approves the spec with `/trama-agent:approve spec docs/spec/02-rules.md`.
