"""Fixed texts of the interface (RN-601, RN-604, RN-702). None of them comes from an LLM.

The texts are shown to the user and stay in Portuguese.
"""

from ipsis.domain import CitationState

# RN-604: exactly like this.
RESULTS_NOTICE = (
    "Conferida significa que o dispositivo existe, está vigente na data da base e, quando há "
    "trecho entre aspas, que ele confere com o texto oficial. Não significa que o argumento "
    "esteja correto. A responsabilidade pela peça é de quem a assina."
)

# RN-702.
PRIVACY_NOTICE = (
    "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM {provider}."
)

# RN-601.
STATE_LABELS = {
    CitationState.CONFERIDA: "Conferida",
    CitationState.CORRIGIDA: "Corrigida",
    CitationState.DIVERGENTE: "Divergente",
    CitationState.FORA_DA_BASE: "Fora da base",
    CitationState.REFERENCIA_GENERICA: "Referência genérica",
}

# RN-605.
FORBIDDEN_WORDS = ("garantido", "100%", "validado juridicamente", "sem erros")

INVALID_INPUT = "Entrada inválida: envie um texto."
INPUT_TOO_LONG = "O texto passa do limite de {limit} caracteres."
DAILY_LIMIT = "Limite diário de {limit} verificações atingido. Tente amanhã."
INTERNAL_ERROR = "Não foi possível verificar o texto agora."
BODY_TOO_LARGE = "Texto grande demais."  # RN-704, before the JSON is read

# RN-706.
ASK_DISABLED = (
    "O modo Perguntar está desligado: o limite mensal de custo do LLM foi atingido ou não foi "
    "definido. O Verificar texto continua, só com extração por regras."
)
ASK_ERROR = "Não foi possível gerar a resposta agora. Tente de novo mais tarde."
