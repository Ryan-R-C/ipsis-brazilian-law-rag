## 5. Extração de citações

**RN-201 — Ordem de extração.** As regras (padrões e parser) rodam primeiro. O LLM só entra nos trechos que têm indício de citação (palavras como "art", "§", "inciso", "alínea", "lei", "decreto" ou um nome de diploma) e que as regras não reconheceram. Toda citação registra seu `metodo_extracao`.

**RN-202 — Formas reconhecidas por regra.** No mínimo as formas abaixo. Cada linha vira ao menos um caso de teste.

| Forma | Exemplo de forma |
| --- | --- |
| artigo + diploma | "art. 186 do CC", "artigo 186 do Código Civil" |
| diploma + artigo | "CF/88, art. 5º" |
| inciso romano sem a palavra "inciso" | "art. 5º, LXXVIII, da CF" |
| nível inferior antes do artigo | "inciso II do art. 1º", "§ 1º do art. 5º", "alínea a do inciso I do art. N" |
| parágrafo único | "parágrafo único do art. N", "art. N, parágrafo único" |
| caput | "caput do art. N" |
| número com ponto de milhar | "art. 1.015 do CPC" |
| artigo acrescido | "art. N-A" |
| lista | "arts. 186 e 187 do CC" |
| intervalo | "arts. 186 a 188 do CC" |
| lei por número | "Lei 8.078/90", "Lei nº 8.078, de 11 de setembro de 1990", "DL 5.452/43" |

**RN-203 — Expansão de listas e intervalos.** Listas DEVEM virar uma citação por dispositivo. Intervalos com até `MAX_INTERVALO` dispositivos também; acima disso, só as duas pontas são validadas.

**RN-204 — Herança de diploma.** Um dispositivo sem diploma explícito herda o último diploma citado no mesmo parágrafo. Se não houver nenhum, a citação recebe T9.

**RN-205 — Ano com dois dígitos.** "aa" vira 20aa quando aa ≤ (ano atual mod 100); caso contrário, 19aa. Ex.: "/90" → 1990.

**RN-206 — Texto citado.** Um trecho entre aspas (retas ou curvas) na mesma frase da citação, imediatamente antes ou depois dela, vira `texto_citado`.

**RN-207 — Referência genérica.** Menção a diploma sem dispositivo recebe tipo GENERICA e estado REFERENCIA_GENERICA. Ela não é validada, só contada.

**RN-208 — Falha da extração por LLM.** Se o LLM falhar ou devolver formato inválido, o trecho é ignorado e a falha é registrada (sem o texto, RN-701). Isso NÃO DEVE bloquear a validação das citações extraídas por regra.
