"""Apoio à extração: texto dobrado, parágrafos, aspas e frases (RN-204, RN-206)."""

import re
import unicodedata

# Fecho de cada abertura de aspas (RN-206: retas ou curvas).
_FECHO = {"“": "”", "«": "»", '"': '"'}
# Abreviações cujo ponto não termina a frase.
_ABREVIACOES = frozenset(
    {
        "art", "arts", "inc", "incs", "al", "als", "n", "no", "nos", "p", "pp", "pag", "pags",
        "fl", "fls", "ex", "dr", "dra", "sr", "sra", "min", "rel", "des", "v", "vs",
        "obs", "par", "num", "dec", "res",
    }
)  # fmt: skip
_FIM_DE_FRASE = re.compile(r"(\w*)([.!?])(?=\s|$)")


def dobrar(texto: str) -> str:
    """Minúsculas e sem acentos, caractere a caractere: as posições continuam as do original."""
    saida = []
    for c in texto:
        base = unicodedata.normalize("NFD", c)[0]
        minuscula = base.lower()
        saida.append(minuscula[0] if minuscula else c)
    return "".join(saida)


def paragrafos(texto: str) -> list[tuple[int, int]]:
    """RN-204: parágrafo é o trecho entre quebras de linha (decisão do usuário, etapa 4)."""
    resultado = []
    inicio = 0
    for m in re.finditer(r"\r\n|\r|\n", texto):
        resultado.append((inicio, m.start()))
        inicio = m.end()
    resultado.append((inicio, len(texto)))
    return [(a, b) for a, b in resultado if texto[a:b].strip()]


def regioes_entre_aspas(texto: str, inicio: int, fim: int) -> list[tuple[int, int]]:
    """RN-206: trechos entre aspas no parágrafo, como (abertura, depois do fechamento)."""
    regioes = []
    i = inicio
    while i < fim:
        fecho = _FECHO.get(texto[i])
        if fecho is not None:
            j = texto.find(fecho, i + 1, fim)
            if j > i + 1:
                regioes.append((i, j + 1))
                i = j + 1
                continue
        i += 1
    return regioes


def termina_frase(trecho: str) -> bool:
    """Há um fim de frase no trecho (ponto de abreviação não conta)."""
    for m in _FIM_DE_FRASE.finditer(trecho):
        if m[2] != "." or dobrar(m[1]) not in _ABREVIACOES:
            return True
    return False


def frases(
    texto: str, inicio: int, fim: int, aspas: list[tuple[int, int]]
) -> list[tuple[int, int]]:
    """Frases do parágrafo (sem os espaços das pontas); pontuação entre aspas não divide."""
    resultado = []
    comeco = inicio
    for m in _FIM_DE_FRASE.finditer(texto, inicio, fim):
        p = m.start(2)
        if any(a <= p < b for a, b in aspas):
            continue
        if m[2] == "." and dobrar(m[1]) in _ABREVIACOES:
            continue
        resultado.append((comeco, p + 1))
        comeco = p + 1
    resultado.append((comeco, fim))
    limpas = []
    for a, b in resultado:
        while a < b and texto[a].isspace():
            a += 1
        while b > a and texto[b - 1].isspace():
            b -= 1
        if a < b:
            limpas.append((a, b))
    return limpas
