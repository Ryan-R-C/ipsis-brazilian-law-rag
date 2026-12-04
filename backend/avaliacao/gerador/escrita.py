"""Escrita de citações a partir do ID canônico (inverso da normalização, RN-202, RN-302, RN-303).

O gerador escreve as citações nas formas que a extração por regra precisa reconhecer.
"""

import re
from enum import StrEnum

from ipsis.base.apelidos import normalizar_nome

_SEGMENTO = re.compile(
    r"^(?:art(?P<art>\d+)(?P<art_l>[A-Z]*)"
    r"|par(?:(?P<par>\d+)(?P<par_l>[A-Z]*)|(?P<unico>unico))"
    r"|inc(?P<inc>\d+)(?P<inc_l>[A-Z]*)"
    r"|ali(?P<ali>[a-z])"
    r"|item(?P<item>\d+))$"
)

_ROMANOS = (
    (1000, "M"),
    (900, "CM"),
    (500, "D"),
    (400, "CD"),
    (100, "C"),
    (90, "XC"),
    (50, "L"),
    (40, "XL"),
    (10, "X"),
    (9, "IX"),
    (5, "V"),
    (4, "IV"),
    (1, "I"),
)

# RN-110: apelidos femininos ("da CF", "da LGPD", "da CLT"); os demais são masculinos.
_FEMININOS = ("cf", "crfb", "constituicao", "carta", "lgpd", "lei", "consolidacao", "clt")


class Forma(StrEnum):
    """Formas da RN-202."""

    DESCENDENTE = "DESCENDENTE"  # "inciso II do art. 1º do CC", "art. 186 do CC"
    VIRGULA = "VIRGULA"  # "art. 5º, LXXVIII, da CF", "art. N, parágrafo único, do CC"
    DIPLOMA_PRIMEIRO = "DIPLOMA_PRIMEIRO"  # "CF/88, art. 5º"


def numero_legal(n: int) -> str:
    """RN-302: ordinal de 1 a 9, cardinal a partir de 10, com ponto de milhar."""
    return f"{n}º" if n <= 9 else f"{n:,}".replace(",", ".")


def romano(n: int) -> str:
    """RN-304: inciso em algarismos romanos."""
    if n <= 0:
        raise ValueError(n)
    partes = []
    for valor, simbolo in _ROMANOS:
        q, n = divmod(n, valor)
        partes.append(simbolo * q)
    return "".join(partes)


def _sufixo(letra: str) -> str:
    return f"-{letra}" if letra else ""


def segmentos(id_dispositivo: str) -> list[re.Match[str]]:
    """Segmentos do ID canônico (RN-303); erro se algum não for reconhecido."""
    _, caminho = id_dispositivo.split(":", 1)
    resultado = []
    for seg in caminho.split("."):
        m = _SEGMENTO.match(seg)
        if m is None:
            raise ValueError(f"segmento desconhecido em {id_dispositivo!r}: {seg!r}")
        resultado.append(m)
    if not resultado or resultado[0]["art"] is None:
        raise ValueError(f"ID sem artigo: {id_dispositivo!r}")
    return resultado


def _nome(m: re.Match[str], *, por_extenso: bool, com_palavra: bool) -> str:
    if m["art"] is not None:
        rotulo = "artigo" if por_extenso else "art."
        return f"{rotulo} {numero_legal(int(m['art']))}{_sufixo(m['art_l'])}"
    if m["unico"]:
        return "parágrafo único"
    if m["par"] is not None:
        return f"§ {numero_legal(int(m['par']))}{_sufixo(m['par_l'])}"
    if m["inc"] is not None:
        r = f"{romano(int(m['inc']))}{_sufixo(m['inc_l'])}"
        return f"inciso {r}" if com_palavra else r
    if m["ali"] is not None:
        return f"alínea {m['ali']}"
    return f"item {m['item']}"


def escrever_dispositivo(
    id_dispositivo: str, forma: Forma, *, por_extenso: bool = False
) -> tuple[str, str]:
    """Escreve o dispositivo sem o diploma. Devolve (texto, gênero do primeiro termo: 'm'/'f').

    Na forma VIRGULA, alíneas e itens são escritos na forma DESCENDENTE.
    """
    segs = segmentos(id_dispositivo)
    profundo = segs[-1]
    feminino = profundo["ali"] is not None
    genero = "f" if feminino else "m"
    usa_virgula = (
        forma is not Forma.DESCENDENTE and profundo["ali"] is None and not profundo["item"]
    )
    if usa_virgula:
        partes = [_nome(s, por_extenso=por_extenso, com_palavra=False) for s in segs]
        return ", ".join(partes), genero
    partes = [_nome(s, por_extenso=por_extenso, com_palavra=True) for s in reversed(segs)]
    return " do ".join(partes), genero


def genero_do_apelido(apelido: str) -> str:
    """Gênero gramatical do apelido (RN-110), para "do CC" / "da CF"."""
    n = normalizar_nome(apelido)
    return (
        "f"
        if any(n == p or n.startswith(p + " ") or n.startswith(p + "/") for p in _FEMININOS)
        else "m"
    )


def _de(genero: str) -> str:
    return "da" if genero == "f" else "do"


def escrever_citacao(
    id_dispositivo: str, apelido: str | None, forma: Forma, *, por_extenso: bool = False
) -> tuple[str, str]:
    """Citação completa (RN-202). Sem apelido, só o dispositivo (RN-204).

    Devolve (citação, gênero do primeiro termo).
    """
    disp, genero = escrever_dispositivo(id_dispositivo, forma, por_extenso=por_extenso)
    if apelido is None:
        return disp, genero
    if forma is Forma.DIPLOMA_PRIMEIRO:
        return f"{apelido}, {disp}", genero_do_apelido(apelido)
    de = _de(genero_do_apelido(apelido))
    if "," in disp:
        return f"{disp}, {de} {apelido}", genero
    return f"{disp} {de} {apelido}", genero


def escrever_t7(id_dispositivo: str, apelido: str) -> str:
    """RN-305 e RN-803 (T7): inciso escrito como parágrafo romano, ou parágrafo como inciso arábico.

    Aceita só inciso ou parágrafo numerado, filho direto do artigo.
    """
    segs = segmentos(id_dispositivo)
    if len(segs) != 2:
        raise ValueError(f"T7 só para filho direto do artigo: {id_dispositivo!r}")
    art, filho = segs
    artigo = _nome(art, por_extenso=False, com_palavra=True)
    if filho["inc"] is not None and not filho["inc_l"]:
        errado = f"§ {romano(int(filho['inc']))}"
    elif filho["par"] is not None and not filho["par_l"]:
        errado = f"inciso {int(filho['par'])}"
    else:
        raise ValueError(f"T7 só para inciso ou parágrafo numerado: {id_dispositivo!r}")
    return f"{errado} do {artigo} {_de(genero_do_apelido(apelido))} {apelido}"
