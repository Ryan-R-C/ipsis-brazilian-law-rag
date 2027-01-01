# Ipsis state

Updated on 2026-12-31 from GitHub. At most 30 lines; the history lives in `docs/memoria/`.

## On main

- All 9 steps of the "Implementation order" in CLAUDE.md are done, one PR each (#3 to #13).
- The refactoring is done (phases 1 to 8i, through 2026-12-13): all the code is in English.
- Evaluation: 440/440, 75 corrections and 0 wrongful corrections (`backend/evaluation/relatorios/resumo.json`, checked against a fresh run by #48).
- Merged on 2026-12-23: extraction fixes for lists and subclauses (#49, #53, #55, #56, RN-202, RN-203, RN-804), complementary laws and decree-laws looked up on LexML (#58, RN-402 step 1), IPv4-mapped IPv6 clients (#47, RN-704), empty `IPSIS_*` parameters (#50), unit tests for text marks (#51), CI caching and timeouts (#54), English agent docs and README (#46, #52, #57).
- Merged on 2026-12-24: tests of harder citation forms and validation paths on the real base (#60, #62, RN-202 to RN-206, RN-301, RN-304, RN-402 to RN-406), the 8 Planalto statutes rebuilt and compared byte for byte in CI (#64, #66, RN-109), and negative tests for the gold-label checker (#65, #66, RN-801).
- Merged on 2026-12-25 and 2026-12-30: the evaluation does not count FORA_DA_BASE as an error (#67, RN-407), one command rebuilds a Planalto statute (#68, through #70, RN-109), and tests of the order of the RN-402 steps (1, 2, 4 and 5c) and of several corrections in one text (#71, and #72 to #74 through #75, RN-505).
- Merged on 2026-12-31: tests that each expanded list or range item is validated separately and that the validator applies its own `MAX_INTERVALO` (#77, RN-403, RN-203), and of the RN-506 notice on every path that changes the number, with step 7 and the length limit (#78).

Open PRs and the test count are not kept here, because they change with every merge: check GitHub and run the tests. CI on `main` was green on 2026-12-31. Where the last session stopped, with the open PRs, is in `.claude/MEMORY.md`.

## Next step

The implementation order is finished. What is left depends on others:

- the real run of the baselines and of T8 (provider key and labeling of the sample);
- RN-802 (real labeled answers) and the RN-701 × RN-802 decision in the RN;
- human review of the base by sampling, and the open cases from the v1.7 review;
- owner decisions raised by the December tests, each listed in the PR that raised it: norm types beyond the four of RN section 4 on LexML (#58); suffixes on paragraphs and clauses, and "até" in ranges (#60); covering the 4 normas.leg.br statutes in CI (#64); FORA_DA_BASE and generic references in the gold labels, and three gaps of `label_problems` (#65); RN-407 when the gold label has an error (#67); text found only in a repealed statute gives T5 alone in step 5, with no counterpart of 3c (#71); a decree read as an alias outside the dictionary (step 1d), so it is never T1 (#73); the RN-206 quote-tie rule written into the RN (#74); a range above `MAX_INTERVALO` validates only its ends, with no warning that the middle went unchecked (#77); a T2 result has no `dispositivo_id`, which the RN does not write (#77); RN-608 against RN-506, since the 200-character cut takes from the end, where the notice is (#78); four RN-404 points about ancestors, several descendants and quotes across provisions (#81); RN-405 points, among them whether the cap cuts the candidates that RN-406 and RN-402 require, and a similarity preselection that can miss the highest score (#82); what "vigente" covers and other points of RN-402 raised by the RN-501 guard (#83) and by the mutant sweeps of the validator (#84) and of extraction, with a wrongful correction when a citation has two quotes (#85), of corrections and the API (#86), of privacy, limits and the cost cap (#87), and of the evaluation (#88), whose wrongful-rate denominator now counts every CORRIGIDA (#89), while whether a CORRIGIDA with no gold label is wrongful stays open; and of ingestion, where an item under a paragraph is dropped without a report line and an article-caput status conflict is listed in one direction only (#90); and, after the RN-107 and RN-103 ingestion fixes, a tie of two norms on the same date and whether a network failure under `--todos` stops only that statute (#91, #92); and of the frontend, among them whether the warnings appear in the RN-602 detail (#93).

## Trama

- Adopted on 2026-12-23 (PR #44, `trama-agent` plugin). Once the first release tag exists in trama, the owner approves the spec with `/trama-agent:approve spec docs/spec/02-rules.md`.
