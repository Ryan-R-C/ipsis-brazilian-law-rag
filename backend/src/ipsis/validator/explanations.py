"""Explanations to the user from templates (RN-608), up to 200 characters per citation.

The fields are IDs, statute names and norms from the base; the user's text never goes in
(RN-701). The templates themselves are user-facing and stay in Portuguese.
"""

from enum import StrEnum

LIMIT = 200  # RN-608


class Reason(StrEnum):
    """Why a citation got its state; the comment names the RN-402 step."""

    GENERIC = "GENERIC"
    OUT_NORM = "OUT_NORM"  # 1a
    T1 = "T1"  # 1b
    OUT_LEXML_UNAVAILABLE = "OUT_LEXML_UNAVAILABLE"  # 1c
    OUT_ALIAS = "OUT_ALIAS"  # 1d
    T9 = "T9"  # 1e
    REPEALED_STATUTE = "REPEALED_STATUTE"  # 2
    OUT_NOT_INGESTED = "OUT_NOT_INGESTED"  # v1.5
    OUT_WITHOUT_ID = "OUT_WITHOUT_ID"  # v1.6: chained suffix (RN-302)
    OUT_STRUCTURE = "OUT_STRUCTURE"  # v1.7: nonstandard structure (RN-105)
    UNREADABLE = "UNREADABLE"  # RN-503
    INVALID_ROMAN = "INVALID_ROMAN"  # RN-304
    T7 = "T7"  # 3a
    T7_REPEALED = "T7_REPEALED"  # 3a, v1.5
    T7_AMBIGUOUS = "T7_AMBIGUOUS"  # v1.5: both readings exist
    T3 = "T3"  # 3b, 5b
    T4 = "T4"  # 3b, 5b
    BLOCK_LOCK = "BLOCK_LOCK"
    STRUCTURE_LOCK = "STRUCTURE_LOCK"  # v1.6 (RN-105)
    T7_STRUCTURE = "T7_STRUCTURE"  # v1.7: 3a to a listed provision (RN-105)
    T7_STRUCTURE_BOTH = "T7_STRUCTURE_BOTH"  # v1.7: both readings, the right one listed
    T4_REPEALED_STATUTE = "T4_REPEALED_STATUTE"  # 3c
    T2 = "T2"  # 3d
    T6 = "T6"  # 4
    CONFERIDA_TEXT = "CONFERIDA_TEXT"  # 5a
    T5 = "T5"  # 5c
    T5_DIVERGENTE = "T5_DIVERGENTE"  # 5d
    CONFERIDA = "CONFERIDA"  # 6
    INTERNAL_ERROR = "INTERNAL_ERROR"  # RN-503
    CORRECTION_IN_LIST = "CORRECTION_IN_LIST"  # RN-503, list item
    CORRECTION_NOT_APPLICABLE = "CORRECTION_NOT_APPLICABLE"  # RN-503 and RN-505
    LLM_CORRECTION = (
        "LLM_CORRECTION"  # RN-503: a citation read by the LLM is not corrected (stage 7)
    )


_TEMPLATES: dict[Reason, str] = {
    Reason.GENERIC: "Referência genérica ao diploma, sem dispositivo: não é conferida.",
    Reason.OUT_NORM: "{norm} não está na base do Ipsis. Os metadados do LexML confirmam "
    "que ela existe; o dispositivo não foi conferido.",
    Reason.T1: "Não há {norm} nos metadados do LexML: o diploma citado não existe.",
    Reason.OUT_LEXML_UNAVAILABLE: "{norm} não está na base do Ipsis, e não foi possível "
    "consultar o LexML para confirmar que ela existe.",
    Reason.OUT_ALIAS: "Diploma fora da base do Ipsis: o nome citado não está entre os "
    "diplomas cobertos.",
    Reason.T9: "Não dá para saber a qual diploma a citação se refere.",
    Reason.REPEALED_STATUTE: "{statute} está revogado: o dispositivo citado não é texto vigente.",
    Reason.OUT_NOT_INGESTED: "{statute} ainda não foi carregado na base do Ipsis; a citação "
    "não foi conferida.",
    Reason.OUT_WITHOUT_ID: "O dispositivo citado tem uma numeração que a base do Ipsis não "
    "representa; a citação não foi conferida.",
    Reason.OUT_STRUCTURE: "Na fonte oficial, a estrutura deste dispositivo não segue o padrão "
    "da base do Ipsis; a citação não foi conferida.",
    Reason.T7_STRUCTURE: "O dispositivo citado não existe; a leitura em outro nível seria {new}, "
    "mas a estrutura dele na fonte oficial não segue o padrão da base. Sem correção.",
    Reason.T7_STRUCTURE_BOTH: "O texto citado é de {new}, lido em outro nível, mas a estrutura "
    "desse dispositivo na fonte oficial não segue o padrão da base. Sem correção.",
    Reason.UNREADABLE: "Não foi possível ler o dispositivo citado; a citação não foi conferida.",
    Reason.INVALID_ROMAN: "O número romano do dispositivo citado é inválido.",
    Reason.T7: "Nível do dispositivo trocado (parágrafo e inciso). Corrigido para {new}.",
    Reason.T7_REPEALED: "Nível do dispositivo trocado, e no nível correto ({new}) ele está "
    "revogado ou vetado.",
    Reason.T7_AMBIGUOUS: "O nível escrito (parágrafo ou inciso) não combina com o número, e as "
    "duas leituras existem, como {new}. Veja os candidatos.",
    Reason.T3: "O dispositivo foi identificado pelo texto citado: {new}. Confira se o "
    "argumento se sustenta com ele.",
    Reason.T4: "O texto citado é de outro diploma. O dispositivo foi identificado pelo texto "
    "citado: {new}. Confira se o argumento se sustenta com ele.",
    Reason.BLOCK_LOCK: "O texto citado é de {new}, mas também aparece em texto de outra "
    "norma reproduzido na base. Sem correção.",
    Reason.STRUCTURE_LOCK: "O texto citado é de {new}, mas a estrutura desse dispositivo "
    "na fonte oficial não segue o padrão da base. Sem correção.",
    Reason.T4_REPEALED_STATUTE: "O texto citado é de diploma revogado ({statute}).",
    Reason.T2: "O dispositivo citado não existe no diploma.",
    Reason.T6: "O dispositivo citado está revogado ou vetado.",
    Reason.CONFERIDA_TEXT: "O dispositivo existe, está vigente, e o trecho entre aspas confere "
    "com o texto oficial.",
    Reason.T5: "O trecho entre aspas não confere com o texto oficial e foi trocado por ele.",
    Reason.T5_DIVERGENTE: "O trecho entre aspas não confere com o texto oficial do dispositivo "
    "citado.",
    Reason.CONFERIDA: "O dispositivo existe e está vigente na data da base.",
    Reason.INTERNAL_ERROR: "Não foi possível conferir a citação.",
    Reason.CORRECTION_IN_LIST: "Pelo nível ou pelo texto, o dispositivo seria {new}, mas a "
    "citação faz parte de uma lista. Sem correção automática.",
    Reason.CORRECTION_NOT_APPLICABLE: "O dispositivo seria {new}, mas a correção não pôde ser "
    "aplicada ao texto com segurança. Sem correção automática.",
    Reason.LLM_CORRECTION: "Esta citação foi reconhecida pelo LLM, não pelas regras. O dispositivo "
    "seria {new}, mas sem correção automática: confira.",
}

_SUPPLEMENTS = {
    "repealed_by": " Revogação: {repealed_by}.",
    "amended_by": " Redação dada por {amended_by}.",
    "recent": " Alterado nos últimos {recent} dias.",
    "candidates": " Veja os candidatos.",
}


def explain(reason: Reason, **fields: object) -> str:
    """RN-608: builds the explanation from the reason's template and the supplements whose
    field is given."""
    text = _TEMPLATES[reason].format(**fields)
    for key, template in _SUPPLEMENTS.items():
        if fields.get(key):
            text += template.format(**fields)
    if len(text) > LIMIT:
        text = text[: LIMIT - 1].rstrip() + "…"
    return text


def templates() -> list[str]:
    """Every template and supplement (for the RN-605 tests)."""
    return [*_TEMPLATES.values(), *_SUPPLEMENTS.values()]


# RN-602: errors and warnings in plain language (names from section 2 of the RN).
ERROR_NAMES = {
    "T1": "Diploma inexistente",
    "T2": "Dispositivo inexistente",
    "T3": "Número trocado",
    "T4": "Diploma trocado",
    "T5": "Texto citado divergente",
    "T6": "Revogado ou alterado",
    "T7": "Hierarquia errada",
    "T8": "Afirmação sem suporte",
    "T9": "Referência ambígua",
}

WARNING_NAMES = {
    "ALTERACAO_RECENTE": "Alterado recentemente",
    "VERIFICACAO_INCOMPLETA": "Verificação incompleta",
    "REDACAO_ALTERADA": "Redação alterada",
}
