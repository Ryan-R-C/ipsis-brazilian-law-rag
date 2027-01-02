## 4. Modelo de dados (contrato mínimo)

```text
Diploma
  id: str                      # "CC", "CPC_1973"
  nome: str
  tipo: CONSTITUICAO | LEI | LEI_COMPLEMENTAR | DECRETO_LEI
  numero: int | None           # None para a CF
  data: date
  urn: str                     # URN LexML vinda da fonte (RN-103)
  revogado: bool
  fonte: str
  url: str
  data_coleta: date

Dispositivo
  id: str                      # "{diploma}:{caminho}" — ver RN-303
  diploma_id: str
  pai_id: str | None
  ordem: int
  rotulo: str                  # como aparece na fonte: "Art. 186", "Parágrafo único", "LXXVIII"
  texto: str                   # texto oficial do próprio dispositivo, sem os filhos
  status: VIGENTE | REVOGADO | VETADO
  revogado_por: str | None
  alterado_por: str | None
  data_ultima_alteracao: date | None

Citacao
  inicio: int                  # posição no texto analisado
  fim: int
  trecho: str                  # como foi escrito
  tipo: ESPECIFICA | GENERICA
  diploma_escrito: str | None
  dispositivo_escrito: str | None
  texto_citado: str | None
  metodo_extracao: REGRA | LLM

ResultadoValidacao
  citacao: Citacao
  estado: CONFERIDA | CORRIGIDA | DIVERGENTE | FORA_DA_BASE | REFERENCIA_GENERICA
  erros: list[T1..T9]
  dispositivo_id: str | None   # dispositivo efetivamente conferido
  dispositivo_trecho_id: str | None  # descendente onde o texto citado foi achado (RN-402, passo 5a)
  correcao: Correcao | None    # só quando CORRIGIDA (RN-502)
  candidatos: list[str]        # até MAX_CANDIDATOS, quando DIVERGENTE
  avisos: list[ALTERACAO_RECENTE | VERIFICACAO_INCOMPLETA | REDACAO_ALTERADA]
  explicacao: str              # gerada por template (RN-608)
  experimental_t8: dict | None # nunca exibido no MVP (RN-408)

Correcao
  original: str
  novo: str
  motivo: T3 | T4 | T5 | T7
  dispositivo_id: str
```

Estados de validação: CONFERIDA, CORRIGIDA, DIVERGENTE e FORA_DA_BASE. REFERENCIA_GENERICA marca o que não é validado. CONFERINDO existe só na interface (RN-606).
