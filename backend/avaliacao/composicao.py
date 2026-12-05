"""Composição do conjunto de teste (RN-802)."""

from collections import Counter

from avaliacao.modelo import INEXISTENTE, Caso
from ipsis.domain import CitationState, ErrorType

# RN-802: tipos com mínimo de casos (T8 é rotulado só à mão e fica fora).
TIPOS_EXIGIDOS = tuple(t for t in ErrorType if t is not ErrorType.T8)


def contar_por_tipo(casos: list[Caso]) -> Counter[ErrorType]:
    """Citações com cada tipo de erro no rótulo-ouro."""
    return Counter(e for caso in casos for c in caso.citacoes for e in c.erros)


def problemas_de_composicao(casos: list[Caso], min_casos_por_tipo: int) -> list[str]:
    """RN-802: cada tipo de T1 a T7 e T9 com o mínimo de casos, e corretas >= erradas."""
    problemas = []
    por_tipo = contar_por_tipo(casos)
    for tipo in TIPOS_EXIGIDOS:
        if por_tipo[tipo] < min_casos_por_tipo:
            problemas.append(f"{tipo}: {por_tipo[tipo]} casos (mínimo {min_casos_por_tipo})")
    citacoes = [c for caso in casos for c in caso.citacoes]
    corretas = sum(1 for c in citacoes if not c.erros)
    erradas = len(citacoes) - corretas
    if corretas < erradas:
        problemas.append(f"corretas ({corretas}) < erradas ({erradas})")
    return problemas


def problemas_de_rotulo(caso: Caso) -> list[str]:
    """RN-801: todo rótulo tem estado coerente com os erros e o dispositivo correto."""
    problemas = []
    if not caso.citacoes:
        problemas.append(f"{caso.id}: sem citação")
    for c in caso.citacoes:
        if caso.texto[c.inicio : c.fim] != c.trecho:
            problemas.append(f"{caso.id}: posição não corresponde ao trecho")
        if c.estado is CitationState.CONFERIDA and c.erros:
            problemas.append(f"{caso.id}: CONFERIDA com erros")
        if c.estado in (CitationState.CORRIGIDA, CitationState.DIVERGENTE) and not c.erros:
            problemas.append(f"{caso.id}: {c.estado} sem tipo de erro")
        if c.estado is CitationState.FORA_DA_BASE:
            if c.erros or c.dispositivo_correto is not None:
                problemas.append(f"{caso.id}: FORA_DA_BASE com erro ou dispositivo")
        elif not c.dispositivo_correto:
            problemas.append(f"{caso.id}: sem dispositivo correto")
        if c.estado is CitationState.CORRIGIDA and c.dispositivo_correto == INEXISTENTE:
            problemas.append(f"{caso.id}: CORRIGIDA para dispositivo inexistente")
        if c.texto_citado is not None and f"“{c.texto_citado}”" not in caso.texto:
            problemas.append(f"{caso.id}: texto citado fora do parágrafo")
    return problemas
