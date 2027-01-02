## 6. Normalização

**RN-301 — Resolução do diploma.** O diploma é resolvido pelo dicionário (RN-110) ou por tipo + número + ano. Um apelido que não está no dicionário não é resolvido (ver RN-402, passo 1).

**RN-302 — Números.** "1º" a "9º" equivalem a "1" a "9". O ponto de milhar é removido ("1.015" → 1015). Sufixos de artigo acrescido ("-A", "-B") são preservados em maiúscula. Isso segue a técnica legislativa da LC 95/1998: numeração ordinal até o nono e cardinal a partir do décimo, e acréscimos identificados pelo mesmo número seguido de letra maiúscula após hífen. Um sufixo encadeado (ex.: "-M-A") não tem ID na RN-303: a extração NÃO DEVE descartar parte dele, e a citação segue para a RN-402 como dispositivo sem ID canônico.

**RN-303 — ID canônico do dispositivo.** Formato `{diploma}:{segmento}[.{segmento}…]`:

| Nível | Segmento | Exemplo |
| --- | --- | --- |
| artigo | `art{n}{LETRA?}` | `CC:art186`, `CPC:art1015`, `…:art{n}A` |
| caput | `cpt` (implícito quando há filho do caput) | `CF:art5.cpt` |
| parágrafo | `par{n}` ou `parunico` | `CF:art5.par1`, `CC:art927.parunico` |
| inciso | `inc{n}` (romano convertido para arábico) | `CF:art5.inc78` |
| alínea | `ali{letra}` | `…inc1.alia` |
| item | `item{n}` | `…alia.item2` |

Um inciso do caput omite o `cpt` (`CF:art5.inc78`); um inciso de parágrafo fica `art{n}.par{n}.inc{n}`. *Nota: o padrão LexML para identificar dispositivos dentro da URN não foi confirmado. Este ID é interno; se o padrão for adotado depois, ele será mapeado a partir daqui.*

**RN-304 — Algarismos romanos.** Incisos são escritos em romanos e convertidos para arábico. Um romano inválido torna a normalização impossível e a citação recebe T2.

**RN-305 — Hierarquia impossível.** Parágrafo com numeral romano (ex.: "§ LXXVIII") ou inciso com número arábico indica possível T7 (RN-402, passo 3a).
