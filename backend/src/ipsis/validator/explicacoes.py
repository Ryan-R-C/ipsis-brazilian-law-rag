"""Explanations to the user from templates (RN-608), up to 200 characters per citation.

The fields are IDs, statute names and norms from the base; the user's text never goes in
(RN-701). The templates themselves are user-facing and stay in Portuguese.
"""

from enum import StrEnum

LIMITE = 200  # RN-608


class Motivo(StrEnum):
    """Why a citation got its state; the comment names the RN-402 step."""

    GENERICA = "GENERICA"
    FORA_NORMA = "FORA_NORMA"  # 1a
    T1 = "T1"  # 1b
    FORA_LEXML_INDISPONIVEL = "FORA_LEXML_INDISPONIVEL"  # 1c
    FORA_APELIDO = "FORA_APELIDO"  # 1d
    T9 = "T9"  # 1e
    DIPLOMA_REVOGADO = "DIPLOMA_REVOGADO"  # 2
    FORA_NAO_INGERIDO = "FORA_NAO_INGERIDO"  # v1.5
    FORA_SEM_ID = "FORA_SEM_ID"  # v1.6: chained suffix (RN-302)
    FORA_ESTRUTURA = "FORA_ESTRUTURA"  # v1.7: nonstandard structure (RN-105)
    ILEGIVEL = "ILEGIVEL"  # RN-503
    ROMANO_INVALIDO = "ROMANO_INVALIDO"  # RN-304
    T7 = "T7"  # 3a
    T7_REVOGADO = "T7_REVOGADO"  # 3a, v1.5
    T7_AMBIGUO = "T7_AMBIGUO"  # v1.5: both readings exist
    T3 = "T3"  # 3b, 5b
    T4 = "T4"  # 3b, 5b
    BLOQUEIO_BLOCO = "BLOQUEIO_BLOCO"
    BLOQUEIO_ESTRUTURA = "BLOQUEIO_ESTRUTURA"  # v1.6 (RN-105)
    T7_ESTRUTURA = "T7_ESTRUTURA"  # v1.7: 3a to a listed provision (RN-105)
    T7_ESTRUTURA_DUAS = "T7_ESTRUTURA_DUAS"  # v1.7: both readings, the right one listed
    T4_DIPLOMA_REVOGADO = "T4_DIPLOMA_REVOGADO"  # 3c
    T2 = "T2"  # 3d
    T6 = "T6"  # 4
    CONFERIDA_TEXTO = "CONFERIDA_TEXTO"  # 5a
    T5 = "T5"  # 5c
    T5_DIVERGENTE = "T5_DIVERGENTE"  # 5d
    CONFERIDA = "CONFERIDA"  # 6
    ERRO_INTERNO = "ERRO_INTERNO"  # RN-503
    CORRECAO_EM_LISTA = "CORRECAO_EM_LISTA"  # RN-503, list item
    CORRECAO_NAO_APLICAVEL = "CORRECAO_NAO_APLICAVEL"  # RN-503 and RN-505
    CORRECAO_LLM = "CORRECAO_LLM"  # RN-503: a citation read by the LLM is not corrected (stage 7)


_TEMPLATES: dict[Motivo, str] = {
    Motivo.GENERICA: "Referência genérica ao diploma, sem dispositivo: não é conferida.",
    Motivo.FORA_NORMA: "{norma} não está na base do Ipsis. Os metadados do LexML confirmam "
    "que ela existe; o dispositivo não foi conferido.",
    Motivo.T1: "Não há {norma} nos metadados do LexML: o diploma citado não existe.",
    Motivo.FORA_LEXML_INDISPONIVEL: "{norma} não está na base do Ipsis, e não foi possível "
    "consultar o LexML para confirmar que ela existe.",
    Motivo.FORA_APELIDO: "Diploma fora da base do Ipsis: o nome citado não está entre os "
    "diplomas cobertos.",
    Motivo.T9: "Não dá para saber a qual diploma a citação se refere.",
    Motivo.DIPLOMA_REVOGADO: "{diploma} está revogado: o dispositivo citado não é texto vigente.",
    Motivo.FORA_NAO_INGERIDO: "{diploma} ainda não foi carregado na base do Ipsis; a citação "
    "não foi conferida.",
    Motivo.FORA_SEM_ID: "O dispositivo citado tem uma numeração que a base do Ipsis não "
    "representa; a citação não foi conferida.",
    Motivo.FORA_ESTRUTURA: "Na fonte oficial, a estrutura deste dispositivo não segue o padrão "
    "da base do Ipsis; a citação não foi conferida.",
    Motivo.T7_ESTRUTURA: "O dispositivo citado não existe; a leitura em outro nível seria {novo}, "
    "mas a estrutura dele na fonte oficial não segue o padrão da base. Sem correção.",
    Motivo.T7_ESTRUTURA_DUAS: "O texto citado é de {novo}, lido em outro nível, mas a estrutura "
    "desse dispositivo na fonte oficial não segue o padrão da base. Sem correção.",
    Motivo.ILEGIVEL: "Não foi possível ler o dispositivo citado; a citação não foi conferida.",
    Motivo.ROMANO_INVALIDO: "O número romano do dispositivo citado é inválido.",
    Motivo.T7: "Nível do dispositivo trocado (parágrafo e inciso). Corrigido para {novo}.",
    Motivo.T7_REVOGADO: "Nível do dispositivo trocado, e no nível correto ({novo}) ele está "
    "revogado ou vetado.",
    Motivo.T7_AMBIGUO: "O nível escrito (parágrafo ou inciso) não combina com o número, e as "
    "duas leituras existem, como {novo}. Veja os candidatos.",
    Motivo.T3: "O dispositivo foi identificado pelo texto citado: {novo}. Confira se o "
    "argumento se sustenta com ele.",
    Motivo.T4: "O texto citado é de outro diploma. O dispositivo foi identificado pelo texto "
    "citado: {novo}. Confira se o argumento se sustenta com ele.",
    Motivo.BLOQUEIO_BLOCO: "O texto citado é de {novo}, mas também aparece em texto de outra "
    "norma reproduzido na base. Sem correção.",
    Motivo.BLOQUEIO_ESTRUTURA: "O texto citado é de {novo}, mas a estrutura desse dispositivo "
    "na fonte oficial não segue o padrão da base. Sem correção.",
    Motivo.T4_DIPLOMA_REVOGADO: "O texto citado é de diploma revogado ({diploma}).",
    Motivo.T2: "O dispositivo citado não existe no diploma.",
    Motivo.T6: "O dispositivo citado está revogado ou vetado.",
    Motivo.CONFERIDA_TEXTO: "O dispositivo existe, está vigente, e o trecho entre aspas confere "
    "com o texto oficial.",
    Motivo.T5: "O trecho entre aspas não confere com o texto oficial e foi trocado por ele.",
    Motivo.T5_DIVERGENTE: "O trecho entre aspas não confere com o texto oficial do dispositivo "
    "citado.",
    Motivo.CONFERIDA: "O dispositivo existe e está vigente na data da base.",
    Motivo.ERRO_INTERNO: "Não foi possível conferir a citação.",
    Motivo.CORRECAO_EM_LISTA: "Pelo nível ou pelo texto, o dispositivo seria {novo}, mas a "
    "citação faz parte de uma lista. Sem correção automática.",
    Motivo.CORRECAO_NAO_APLICAVEL: "O dispositivo seria {novo}, mas a correção não pôde ser "
    "aplicada ao texto com segurança. Sem correção automática.",
    Motivo.CORRECAO_LLM: "Esta citação foi reconhecida pelo LLM, não pelas regras. O dispositivo "
    "seria {novo}, mas sem correção automática: confira.",
}

_SUPPLEMENTS = {
    "revogado_por": " Revogação: {revogado_por}.",
    "alterado_por": " Redação dada por {alterado_por}.",
    "recente": " Alterado nos últimos {recente} dias.",
    "candidatos": " Veja os candidatos.",
}


def explicar(motivo: Motivo, **campos: object) -> str:
    """RN-608: builds the explanation from the reason's template and the supplements whose
    field is given."""
    text = _TEMPLATES[motivo].format(**campos)
    for key, template in _SUPPLEMENTS.items():
        if campos.get(key):
            text += template.format(**campos)
    if len(text) > LIMITE:
        text = text[: LIMITE - 1].rstrip() + "…"
    return text


def templates() -> list[str]:
    """Every template and supplement (for the RN-605 tests)."""
    return [*_TEMPLATES.values(), *_SUPPLEMENTS.values()]


# RN-602: errors and warnings in plain language (names from section 2 of the RN).
NOMES_DE_ERRO = {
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

NOMES_DE_AVISO = {
    "ALTERACAO_RECENTE": "Alterado recentemente",
    "VERIFICACAO_INCOMPLETA": "Verificação incompleta",
    "REDACAO_ALTERADA": "Redação alterada",
}
