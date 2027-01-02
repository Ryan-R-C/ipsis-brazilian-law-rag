## 3. Base scope

**RN-101 — Covered statutes.** The base MUST contain exactly these statutes in force (in the type column, *Lei* = law and *Decreto-Lei* = decree-law):

| ID | Statute | Type and number | Date |
| --- | --- | --- | --- |
| CF | Constituição da República Federativa do Brasil | Constituição | 05/10/1988 |
| CC | Código Civil | Lei 10.406 | 10/01/2002 |
| CPC | Código de Processo Civil | Lei 13.105 | 16/03/2015 |
| CP | Código Penal | Decreto-Lei 2.848 | 07/12/1940 |
| CPP | Código de Processo Penal | Decreto-Lei 3.689 | 03/10/1941 |
| CLT | Consolidação das Leis do Trabalho | Decreto-Lei 5.452 | 01/05/1943 |
| CDC | Código de Defesa do Consumidor | Lei 8.078 | 11/09/1990 |
| CTN | Código Tributário Nacional | Lei 5.172 | 25/10/1966 |
| ECA | Estatuto da Criança e do Adolescente | Lei 8.069 | 13/07/1990 |
| LGPD | Lei Geral de Proteção de Dados Pessoais | Lei 13.709 | 14/08/2018 |

**RN-102 — Statutes for diagnosis only.** The base MUST also contain, marked as repealed, the CPC/1973 (ID `CPC_1973`, Lei 5.869, 11/01/1973) and the CC/1916 (ID `CC_1916`, Lei 3.071, 01/01/1916). They serve only to diagnose T4 and T6 and never produce CONFERIDA.

**RN-103 — Checking the identifiers.** During ingestion, the type, number and date of each statute MUST be checked against the metadata of the official source; if they differ, the ingestion of that statute stops. The statute's LexML URN MUST come from the source, never be assembled by hand. *(The tables of RN-101 and RN-102 were also written by an LLM: ingestion is what confirms them.)*

**RN-104 — Official source.** Each statute MUST have a single registered canonical source (`fonte`, `url`, `data_coleta`). Only official sources count: Planalto, Senado (normas.leg.br and open data), LexML and Câmara. It MUST NOT use private sites.

**RN-105 — Granularity.** Each provision MUST be stored separately, down to the item level, with its position in the hierarchy (parent and children) and its order. Text of another norm reproduced inside the provision that amends it (e.g.: "… passa a vigorar com a seguinte redação: …", "… comes into force with the following wording: …") does not become a provision of the statute and does not enter its text. It is stored separately, linked to the provision that contains the amendment, and counted in the ingestion report. When the source places a provision in a hierarchy that RN-303 does not represent (e.g.: *incisos* inside an *alínea*), it goes to the nearest level that RN-303 accepts, and the ingestion report lists that provision as having a **non-standard structure**, with the position it has in the source (e.g.: *inciso* of *alínea* a). See the blocks in RN-402.

**RN-106 — Provision status.** Each provision MUST have `status` ∈ {`VIGENTE`, `REVOGADO`, `VETADO`}. Ingestion MUST recognize the markings of the official text, such as "(Revogado)", "(Revogada pela Lei …)" and "(VETADO)" (repealed, repealed by Law …, vetoed). When the source indicates the repealing norm, it goes in `revogado_por`. Court decisions do not change text or status in the base: versions of the source produced by a court decision are ignored (case law is out of scope, section 13). When the source marks the article and its *caput* with different statuses (e.g.: article repealed and *caput* reinstated), the status of the *caput* in force applies, with its text, norm and annotations; the case is listed in the ingestion report. Suppression of a provision by a later norm is equivalent to repeal, and that norm goes in `revogado_por`. Suppression of applicability only (e.g.: temporary suspension of effect) does not change the status. A provision moved to another position (e.g.: by a constitutional amendment that reorganizes sections) stays only in the new position, with the history of the previous one. A provision included by a provisional measure (*medida provisória*) and later included with the same text by the conversion law is kept once, as included by the law; if the texts differ, ingestion records an error in the report. Both cases are counted in the ingestion report.

**RN-107 — Last amendment.** When the source indicates that the provision's wording was given by another norm or that the provision was included by another norm (e.g.: "(Redação dada pela Lei nº …)", "(Incluído pela Lei nº …)", that is, wording given by, or included by, Law no. …), that norm goes in `alterado_por` and its date in `data_ultima_alteracao`. If there is more than one, the most recent applies. If the source does not give the full date of the norm, it is looked up in the LexML metadata; if it is still missing, the field stays empty and the case is counted in the ingestion report. When the source indicates restored wording (e.g.: because a provisional measure lost effect), the norm that gave the restored wording applies; if it is the original wording, `alterado_por` and `data_ultima_alteracao` stay empty. Like renumbering, moving a provision does not count as an amendment. Wording enacted after a veto is overridden counts as given by the vetoed law, with its date. Wording corrected by a rectification counts as given by the rectified norm, with its date. A wording adjustment caused by another amendment (e.g.: punctuation changed when an *inciso* is included) counts as an amendment by the norm that caused it.

**RN-108 — Validity in time.** The base represents only the text in force on the `data_coleta`. There is no multi-validity (text as of the date of the facts) in the MVP.

**RN-109 — Update and base date.** The base MUST be rebuildable by a single command and updated every `INTERVALO_ATUALIZACAO_DIAS`. The "base date" shown to the user is the earliest `data_coleta` among the statutes.

**RN-110 — Aliases.** Name resolution uses a closed, versioned dictionary. The comparison ignores case, accents and extra spaces.

| Expressions | Resolves to |
| --- | --- |
| CF, CF/88, CRFB, CRFB/88, Constituição, Constituição Federal, Constituição Federal de 1988, Carta Magna, Constituição da República Federativa do Brasil | CF |
| CC, CC/02, CC/2002, Código Civil, NCC, Novo Código Civil, Código Civil de 2002 | CC |
| CC/16, CC/1916, Código Civil de 1916, antigo Código Civil, Código Civil dos Estados Unidos do Brasil | CC_1916 |
| CPC, CPC/15, CPC/2015, NCPC, Novo CPC, CPC de 2015, Código de Processo Civil, Novo Código de Processo Civil, Código de Processo Civil de 2015 | CPC |
| CPC/73, CPC/1973, CPC de 1973, antigo CPC, Código de Processo Civil de 1973 | CPC_1973 |
| CP, Código Penal | CP |
| CPP, Código de Processo Penal | CPP |
| CLT, Consolidação das Leis do Trabalho | CLT |
| CDC, Código de Defesa do Consumidor, Código de Proteção e Defesa do Consumidor | CDC |
| CTN, Código Tributário Nacional | CTN |
| ECA, Estatuto da Criança e do Adolescente | ECA |
| LGPD, Lei Geral de Proteção de Dados, Lei Geral de Proteção de Dados Pessoais | LGPD |

The table includes the full name of each statute of RN-101 and RN-102. When the full name of a repealed statute is the same as that of one in force (the CPC/1973 is also called "Código de Processo Civil"), the following rule applies. "Código Civil" and "CPC" with no year resolve to the statute in force; with an old year or with the qualifier "antigo" (old), to the repealed one. Statutes are also resolved by type + number + year (RN-301).
