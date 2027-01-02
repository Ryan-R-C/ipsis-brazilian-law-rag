## 5. Citation extraction

**RN-201 — Extraction order.** The rules (patterns and parser) run first. The LLM comes in only for the passages that show signs of a citation (words such as "art", "§", "inciso", "alínea", "lei", "decreto" or a statute name) and that the rules did not recognize. Every citation records its `metodo_extracao`.

**RN-202 — Forms recognized by rule.** At least the forms below. Each row becomes at least one test case.

| Form | Example of the form |
| --- | --- |
| article + statute | "art. 186 do CC", "artigo 186 do Código Civil" |
| statute + article | "CF/88, art. 5º" |
| Roman-numeral *inciso* without the word "inciso" | "art. 5º, LXXVIII, da CF" |
| lower level before the article | "inciso II do art. 1º", "§ 1º do art. 5º", "alínea a do inciso I do art. N" |
| sole paragraph (*parágrafo único*) | "parágrafo único do art. N", "art. N, parágrafo único" |
| caput | "caput do art. N" |
| number with a thousands dot | "art. 1.015 do CPC" |
| added article | "art. N-A" |
| list | "arts. 186 e 187 do CC" |
| range | "arts. 186 a 188 do CC" |
| law by number | "Lei 8.078/90", "Lei nº 8.078, de 11 de setembro de 1990", "DL 5.452/43" |

**RN-203 — Expanding lists and ranges.** Lists MUST become one citation per provision. So MUST ranges with up to `MAX_INTERVALO` provisions; above that, only the two ends are validated.

**RN-204 — Statute inheritance.** A provision with no explicit statute inherits the last statute cited in the same paragraph. If there is none, the citation gets T9.

**RN-205 — Two-digit year.** "aa" becomes 20aa when aa ≤ (current year mod 100); otherwise, 19aa. E.g.: "/90" → 1990.

**RN-206 — Quoted text.** A passage in quotation marks (straight or curly) in the same sentence as the citation, immediately before or after it, becomes `texto_citado`.

**RN-207 — Generic reference.** A mention of a statute with no provision gets type GENERICA and state REFERENCIA_GENERICA. It is not validated, only counted.

**RN-208 — Failure of the LLM extraction.** If the LLM fails or returns an invalid format, the passage is ignored and the failure is logged (without the text, RN-701). This MUST NOT block the validation of the citations extracted by rule.
