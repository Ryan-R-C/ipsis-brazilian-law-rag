## 6. Normalization

**RN-301 — Statute resolution.** The statute is resolved through the dictionary (RN-110) or by type + number + year. An alias that is not in the dictionary is not resolved (see RN-402, step 1).

**RN-302 — Numbers.** "1º" to "9º" are equivalent to "1" to "9". The thousands dot is removed ("1.015" → 1015). Added-article suffixes ("-A", "-B") are kept in upper case. This follows the legislative drafting technique of LC 95/1998 (*Lei Complementar*, a complementary law): ordinal numbering up to the ninth and cardinal from the tenth on, and additions identified by the same number followed by a hyphen and an upper-case letter. A chained suffix (e.g.: "-M-A") has no ID in RN-303: extraction MUST NOT drop part of it, and the citation goes on to RN-402 as a provision with no canonical ID.

**RN-303 — Canonical provision ID.** Format `{diploma}:{segmento}[.{segmento}…]` (statute, then segments):

| Level | Segment | Example |
| --- | --- | --- |
| article | `art{n}{LETRA?}` | `CC:art186`, `CPC:art1015`, `…:art{n}A` |
| caput | `cpt` (implicit when the *caput* has a child) | `CF:art5.cpt` |
| paragraph | `par{n}` or `parunico` | `CF:art5.par1`, `CC:art927.parunico` |
| inciso | `inc{n}` (Roman numeral converted to Arabic) | `CF:art5.inc78` |
| alínea | `ali{letra}` | `…inc1.alia` |
| item | `item{n}` | `…alia.item2` |

An *inciso* of the *caput* omits `cpt` (`CF:art5.inc78`); an *inciso* of a paragraph is `art{n}.par{n}.inc{n}`. *Note: the LexML standard for identifying provisions inside the URN has not been confirmed. This ID is internal; if that standard is adopted later, it will be mapped from this one.*

**RN-304 — Roman numerals.** *Incisos* are written in Roman numerals and converted to Arabic. An invalid Roman numeral makes normalization impossible, and the citation gets T2.

**RN-305 — Impossible hierarchy.** A paragraph with a Roman numeral (e.g.: "§ LXXVIII") or an *inciso* with an Arabic number indicates a possible T7 (RN-402, step 3a).
