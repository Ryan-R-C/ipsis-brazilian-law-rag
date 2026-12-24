# Ipsis state

Updated on 2026-12-24 from GitHub. At most 30 lines; the history lives in `docs/memoria/`.

## On main

- All 9 steps of the "Implementation order" in CLAUDE.md are done, one PR each (#3 to #13).
- The refactoring is done (phases 1 to 8i, through 2026-12-13): all the code is in English.
- Evaluation: 440/440, 75 corrections and 0 wrongful corrections (`backend/evaluation/relatorios/resumo.json`, checked against a fresh run by #48).
- Merged on 2026-12-23: extraction fixes for lists and subclauses (#49, #53, #55, #56, RN-202, RN-203, RN-804), complementary laws and decree-laws looked up on LexML (#58, RN-402 step 1), IPv4-mapped IPv6 clients (#47, RN-704), empty `IPSIS_*` parameters (#50), unit tests for text marks (#51), CI caching and timeouts (#54), English agent docs and README (#46, #52, #57).

Open PRs and the test count are not kept here, because they change with every merge: check GitHub and run the tests. CI on `main` was green on 2026-12-24.

## Next step

The implementation order is finished. What is left depends on others:

- the real run of the baselines and of T8 (provider key and labeling of the sample);
- RN-802 (real labeled answers) and the RN-701 × RN-802 decision in the RN;
- human review of the base by sampling, and the open cases from the v1.7 review.

## Trama

- Adopted on 2026-12-23 (PR #44, `trama-agent` plugin). Once the first release tag exists in trama, the owner approves the spec with `/trama-agent:approve spec docs/spec/02-rules.md`.
