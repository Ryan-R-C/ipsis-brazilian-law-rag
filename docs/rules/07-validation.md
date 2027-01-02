## 7. Validation

**RN-401 — Determinism.** With the same base and the same citation, the validator always produces the same result. No LLM call decides the `estado`.

**RN-402 — Order of checks.** For each specific citation, the first condition met decides the result.

1. **The statute was not resolved.**
   - a. It is a norm identified by type + number + year, outside the base, that exists in the LexML metadata → FORA_DA_BASE.
   - b. It is a norm identified by type + number + year that does not exist in the LexML metadata → T1, DIVERGENTE.
   - c. LexML is unavailable → FORA_DA_BASE with warning VERIFICACAO_INCOMPLETA.
   - d. It is an alias outside the dictionary → FORA_DA_BASE.
   - e. There is no statute (RN-204), or the alias matches more than one statute → T9, DIVERGENTE, with the possible statutes as candidates.
2. **The citation explicitly points to a repealed statute** (CPC_1973, CC_1916) → T6, DIVERGENTE, with an explanation that the statute is repealed.
3. **The provision does not exist in the statute.**
   - a. There is an impossible hierarchy (RN-305), the reading at the correct level exists and is unique, and, if there is quoted text, it matches (RN-404, even if short) that reading. If that reading is in force → T7, CORRIGIDA; if it is REVOGADO or VETADO → T7 + T6, DIVERGENTE, with it as a candidate. If the quoted text does not match it, go on to step 3b.
   - b. The quoted text matches (RN-404) exactly one provision of the base in force → CORRIGIDA to it: T3 if it is from the same statute, T4 if it is from another.
   - c. The quoted text matches only a provision of a repealed statute → T4 + T6, DIVERGENTE (e.g.: "esse texto é do CPC/1973", "this text is from the CPC/1973").
   - d. None of the cases above → T2, DIVERGENTE, with candidates (RN-405).
4. **The provision exists, but is REVOGADO or VETADO** → T6, DIVERGENTE. The explanation includes `revogado_por`, when there is one.
5. **The provision exists, is in force and there is quoted text.**
   - a. The quoted text matches the cited provision, including when the passage belongs to one of its descendants (e.g.: a passage of an *inciso* cited only as "art. 5º") → CONFERIDA. The `dispositivo_id` is that of the cited provision, and `dispositivo_trecho_id` points to the deepest descendant where the passage was found (or to the cited provision itself). This case never produces CORRIGIDA.
   - b. The quoted text matches exactly one other provision in force, which is not a descendant of the cited one → CORRIGIDA: T3 if it is from the same statute, T4 if it is from another.
   - c. The quoted text has at least `MIN_PALAVRAS_TEXTO_CITADO` words, the similarity with the cited provision is ≥ `LIMIAR_SIMILARIDADE_T5` and no other provision matches → T5, CORRIGIDA: the quoted text is replaced by the official one. If the provision has `alterado_por`, T6 and the warning REDACAO_ALTERADA are added too.
   - d. None of the cases above → T5, DIVERGENTE.
6. **The provision exists, is in force and there is no quoted text** → CONFERIDA. Here only existence and being in force are checked; a wrong number with no quoted text shows up only in the T8 experiment (RN-408).
7. **Later warning:** a CONFERIDA or CORRIGIDA citation whose provision has `data_ultima_alteracao` within the last `DIAS_ALTERACAO_RECENTE` days gets the warning ALTERACAO_RECENTE.

**Impossible hierarchy with both readings.** Before step 4, if there is an impossible hierarchy (RN-305) and both the written provision and the reading at the correct level exist in the base:

- no quoted text → T7, DIVERGENTE, with both readings as candidates;
- quoted text that matches (RN-404, even if short) only the reading at the correct level → as in step 3a;
- quoted text that matches only the written provision → steps 4 to 6 follow with it;
- in all other cases → T7, DIVERGENTE, with both readings as candidates.

**Statute not yet ingested.** After step 2, if the statute was resolved (RN-301) but is not in the base, the result is FORA_DA_BASE with warning VERIFICACAO_INCOMPLETA. *(This is the case of the RN-101 statutes whose ingestion has not been done yet; it is not an error of whoever cites.)*

**Provision with no canonical ID.** After step 2, if the written provision has a chained suffix (RN-302), the result is FORA_DA_BASE with warning VERIFICACAO_INCOMPLETA. This case never produces CONFERIDA or CORRIGIDA.

**Citation of a non-standard structure.** After step 2, if the cited provision is one of those listed as having a non-standard structure (RN-105), or is the position that one of them has in the source (e.g.: *inciso* of *alínea* a), the result is FORA_DA_BASE with warning VERIFICACAO_INCOMPLETA, with or without quoted text.

**Correction blocked by a non-standard structure.** In steps 3b and 5b, if the provision found is listed as having a non-standard structure (RN-105), or has a listed descendant, there is no correction. The result is DIVERGENTE, with the error type the correction would have had (T3 or T4), and the provision found as a candidate. In step 3a and in the impossible hierarchy with both readings, if the reading at the correct level is listed, there is no correction: the result is T7, DIVERGENTE, with that reading as a candidate.

**Correction blocked by an amendment block.** In steps 3b and 5b, if the quoted text also matches (RN-404) a text of another norm reproduced in a provision of the base (RN-105), there is no correction. The result is DIVERGENTE, with the error type the correction would have had (T3 or T4), and the candidates include the provision found and the provision that reproduces the text.

**RN-403 — Lists and ranges.** Each expanded citation (RN-203) is validated separately.

**RN-404 — When the quoted text "matches".** First, both texts are normalized: Unicode NFC, lower case, collapsed spaces, unified quotation marks and dashes, final punctuation removed, annotations such as "(Redação dada…)" removed and provision labels ("Art. 5º", "§ 1º", "Parágrafo único", "I –", "a)") removed. The quoted text matches when, after that, it is a contiguous passage of the official text and has at least `MIN_PALAVRAS_TEXTO_CITADO` words. A shorter quoted text may confirm the cited provision itself (step 5a), but MUST NOT be used to look for another provision (steps 3b and 5b).

The quoted text is compared with the full text of the provision: its own text followed by the text of its descendants, in the order of the base. When looking for another provision (steps 3b and 5b), only the deepest provision whose full text contains the quoted text counts; its ancestors do not count as another provision for RN-406.

**RN-405 — Candidates.** When the result is DIVERGENTE, the system shows up to `MAX_CANDIDATOS` candidates, in this order of priority: highest similarity with the quoted text; lexical and semantic search for the sentence of the claim in the same statute; neighboring provisions (two articles before and two after). A candidate never becomes an automatic correction.

**RN-406 — Uniqueness.** "Exactly one" means that a single provision of the base in force meets the criterion. If two or more meet it, the result is DIVERGENTE, with those provisions as candidates.

**RN-407 — FORA_DA_BASE is not an error.** This state counts neither as a divergence in the interface nor as a detection failure in the evaluation.

**RN-408 — Experimental T8.** With `T8_EXPERIMENTAL` on, a judge (LLM) assesses whether the checked provision supports the claim. The result goes only to `experimental_t8` and to the evaluation. It MUST NOT change the `estado` and MUST NOT be shown in the MVP.
