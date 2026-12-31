# Ipsis state

Updated on 2026-12-30 from GitHub. At most 30 lines; the history lives in `docs/memoria/`.

## On main

- All 9 steps of the "Implementation order" in CLAUDE.md are done, one PR each (#3 to #13).
- The refactoring is done (phases 1 to 8i, through 2026-12-13): all the code is in English.
- Evaluation: 440/440, 75 corrections and 0 wrongful corrections (`backend/evaluation/relatorios/resumo.json`, checked against a fresh run by #48).
- Merged on 2026-12-23: extraction fixes for lists and subclauses (#49, #53, #55, #56, RN-202, RN-203, RN-804), complementary laws and decree-laws looked up on LexML (#58, RN-402 step 1), IPv4-mapped IPv6 clients (#47, RN-704), empty `IPSIS_*` parameters (#50), unit tests for text marks (#51), CI caching and timeouts (#54), English agent docs and README (#46, #52, #57).
- Merged on 2026-12-24: tests of harder citation forms and validation paths on the real base (#60, #62, RN-202 to RN-206, RN-301, RN-304, RN-402 to RN-406), the 8 Planalto statutes rebuilt and compared byte for byte in CI (#64, #66, RN-109), and negative tests for the gold-label checker (#65, #66, RN-801).
- Merged on 2026-12-25 and 2026-12-30: the evaluation does not count FORA_DA_BASE as an error (#67, RN-407), one command rebuilds a Planalto statute (#68, through #70, RN-109), and tests of the order of the RN-402 steps (1, 2, 4 and 5c) and of several corrections in one text (#71, and #72 to #74 through #75, RN-505).

Open PRs and the test count are not kept here, because they change with every merge: check GitHub and run the tests. CI on `main` was green on 2026-12-30.

## Next step

The implementation order is finished. What is left depends on others:

- the real run of the baselines and of T8 (provider key and labeling of the sample);
- RN-802 (real labeled answers) and the RN-701 × RN-802 decision in the RN;
- human review of the base by sampling, and the open cases from the v1.7 review;
- owner decisions raised by the December tests, each listed in the PR that raised it: norm types beyond the four of RN section 4 on LexML (#58); suffixes on paragraphs and clauses, and "até" in ranges (#60); covering the 4 normas.leg.br statutes in CI (#64); FORA_DA_BASE and generic references in the gold labels, and three gaps of `label_problems` (#65); RN-407 when the gold label has an error (#67); text found only in a repealed statute gives T5 alone in step 5, with no counterpart of 3c (#71); a decree read as an alias outside the dictionary (step 1d), so it is never T1 (#73); the RN-206 quote-tie rule written into the RN (#74).

## Trama

- Adopted on 2026-12-23 (PR #44, `trama-agent` plugin). Once the first release tag exists in trama, the owner approves the spec with `/trama-agent:approve spec docs/spec/02-rules.md`.
