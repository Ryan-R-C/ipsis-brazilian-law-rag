## 8. Correction and regeneration

**RN-501 — Single origin of CORRIGIDA.** Only the steps of RN-402 marked as CORRIGIDA can produce this state.

**RN-502 — The original is kept.** Every correction stores `original`, `novo`, `motivo` and `dispositivo_id`, and the interface shows the original struck through.

**RN-503 — When in doubt, DIVERGENTE.** Any exception, tie or missing data during the validation of a citation results in DIVERGENTE, never in CORRIGIDA or CONFERIDA.

**RN-504 — Regeneration (Ask mode only).** If the answer has at least one DIVERGENTE citation, the system regenerates up to `MAX_REGENERACOES` time(s). The LLM receives the list of divergent citations, with explanations and the official texts retrieved, and the new answer is validated. The version with fewer DIVERGENTE citations is kept; in case of a tie, the regenerated one.

**RN-505 — Verify text mode.** In this mode there is no regeneration, and the user's text changes only in the marked corrections.

**RN-506 — Warning when the number changes.** In a T3 or T4 correction, the explanation MUST say that the provision was identified by the quoted text and that the argument needs to be checked.
