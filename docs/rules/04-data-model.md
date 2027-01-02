## 4. Data model (minimum contract)

Type, field and value names are kept in Portuguese, as in the original specification.

```text
Diploma
  id: str                      # "CC", "CPC_1973"
  nome: str
  tipo: CONSTITUICAO | LEI | LEI_COMPLEMENTAR | DECRETO_LEI
  numero: int | None           # None for the CF
  data: date
  urn: str                     # LexML URN taken from the source (RN-103)
  revogado: bool
  fonte: str
  url: str
  data_coleta: date

Dispositivo
  id: str                      # "{diploma}:{caminho}" — see RN-303
  diploma_id: str
  pai_id: str | None
  ordem: int
  rotulo: str                  # as it appears in the source: "Art. 186", "Parágrafo único", "LXXVIII"
  texto: str                   # official text of the provision itself, without its children
  status: VIGENTE | REVOGADO | VETADO
  revogado_por: str | None
  alterado_por: str | None
  data_ultima_alteracao: date | None

Citacao
  inicio: int                  # position in the analyzed text
  fim: int
  trecho: str                  # as written
  tipo: ESPECIFICA | GENERICA
  diploma_escrito: str | None
  dispositivo_escrito: str | None
  texto_citado: str | None
  metodo_extracao: REGRA | LLM

ResultadoValidacao
  citacao: Citacao
  estado: CONFERIDA | CORRIGIDA | DIVERGENTE | FORA_DA_BASE | REFERENCIA_GENERICA
  erros: list[T1..T9]
  dispositivo_id: str | None   # provision actually checked
  dispositivo_trecho_id: str | None  # descendant where the quoted text was found (RN-402, step 5a)
  correcao: Correcao | None    # only when CORRIGIDA (RN-502)
  candidatos: list[str]        # up to MAX_CANDIDATOS, when DIVERGENTE
  avisos: list[ALTERACAO_RECENTE | VERIFICACAO_INCOMPLETA | REDACAO_ALTERADA]
  explicacao: str              # generated from a template (RN-608)
  experimental_t8: dict | None # never shown in the MVP (RN-408)

Correcao
  original: str
  novo: str
  motivo: T3 | T4 | T5 | T7
  dispositivo_id: str
```

Validation states: CONFERIDA, CORRIGIDA, DIVERGENTE and FORA_DA_BASE. REFERENCIA_GENERICA marks what is not validated. CONFERINDO exists only in the interface (RN-606).
