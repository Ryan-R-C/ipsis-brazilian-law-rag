"""Textos fixos da interface (RN-601, RN-604, RN-702). Nenhum deles vem de LLM."""

from ipsis.domain import EstadoCitacao

# RN-604: exatamente assim.
AVISO_RESULTADOS = (
    "Conferida significa que o dispositivo existe, está vigente na data da base e, quando há "
    "trecho entre aspas, que ele confere com o texto oficial. Não significa que o argumento "
    "esteja correto. A responsabilidade pela peça é de quem a assina."
)

# RN-702.
AVISO_PRIVACIDADE = (
    "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM {provedor}."
)

# RN-601.
ROTULOS_DE_ESTADO = {
    EstadoCitacao.CONFERIDA: "Conferida",
    EstadoCitacao.CORRIGIDA: "Corrigida",
    EstadoCitacao.DIVERGENTE: "Divergente",
    EstadoCitacao.FORA_DA_BASE: "Fora da base",
    EstadoCitacao.REFERENCIA_GENERICA: "Referência genérica",
}

# RN-605.
VOCABULARIO_PROIBIDO = ("garantido", "100%", "validado juridicamente", "sem erros")

ENTRADA_INVALIDA = "Entrada inválida: envie um texto."
ENTRADA_LONGA = "O texto passa do limite de {limite} caracteres."
LIMITE_DIARIO = "Limite diário de {limite} verificações atingido. Tente amanhã."
ERRO_INTERNO = "Não foi possível verificar o texto agora."
CORPO_GRANDE_DEMAIS = "Texto grande demais."  # RN-704, before the JSON is read

# RN-706.
PERGUNTAR_DESLIGADO = (
    "O modo Perguntar está desligado: o limite mensal de custo do LLM foi atingido ou não foi "
    "definido. O Verificar texto continua, só com extração por regras."
)
ERRO_PERGUNTAR = "Não foi possível gerar a resposta agora. Tente de novo mais tarde."
