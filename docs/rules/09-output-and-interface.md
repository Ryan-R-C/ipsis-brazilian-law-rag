## 9. Output and interface

**RN-601 — Visible states.** Each citation is marked with a color, an icon and a label; color never appears alone. The labels are interface texts, in Portuguese, followed by their meaning in English.

| State | Label | Color |
| --- | --- | --- |
| CONFERIDA | `Conferida` (verified) | green |
| CORRIGIDA | `Corrigida` (corrected) | blue |
| DIVERGENTE | `Divergente` (divergent) | yellow |
| FORA_DA_BASE | `Fora da base` (outside the base) | gray |
| REFERENCIA_GENERICA | `Referência genérica` (generic reference) | no highlight; only counted |
| CONFERINDO (transient) | `Conferindo…` (checking…) | neutral |

**RN-602 — Citation detail.** On hover or click, the user sees: the official text of the provision, a link to the source, the base date, errors in plain language, the correction (if any) and the candidates (if any).

**RN-603 — Base date.** The base date (RN-109) is always visible.

**RN-604 — Fixed notice.** This text MUST appear exactly like this next to the results: "Conferida significa que o dispositivo existe, está vigente na data da base e, quando há trecho entre aspas, que ele confere com o texto oficial. Não significa que o argumento esteja correto. A responsabilidade pela peça é de quem a assina."

*(In English, for reference only; the interface shows the Portuguese text above: "Verified means that the provision exists, is in force on the base date and, when there is a passage in quotation marks, that it matches the official text. It does not mean that the argument is correct. Responsibility for the document lies with whoever signs it.")*

**RN-605 — Forbidden vocabulary.** The interface MUST NOT use "garantido", "100%", "validado juridicamente" or "sem erros" ("guaranteed", "100%", "legally validated", "error-free").

**RN-606 — Streaming.** In Ask mode, the text streams in and the citations stay as CONFERINDO until there is a result. The answer is only presented as complete after validation and any regeneration.

**RN-607 — Summary.** The top of the result shows the count of citations per state.

**RN-608 — Template explanations.** The explanations to the user come from templates, not from an LLM, and have at most 200 characters per citation.
