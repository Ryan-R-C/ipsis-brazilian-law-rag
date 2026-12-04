"""Números de dispositivos e anos (RN-205, RN-302, RN-304)."""

import re
from datetime import date

_ROMANO_VALIDO = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_VALORES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
_SIMBOLOS = (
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


def numero_legal(escrito: str) -> int:
    """RN-302: "1º" a "9º" valem 1 a 9; o ponto de milhar é removido ("1.015" → 1015)."""
    return int(re.sub(r"[^\d]", "", escrito))


def de_romano(escrito: str) -> int | None:
    """RN-304: converte o romano para arábico; None se o romano for inválido."""
    r = escrito.upper()
    if not r or not _ROMANO_VALIDO.match(r):
        return None
    total = 0
    for i, c in enumerate(r):
        v = _VALORES[c]
        total += -v if i + 1 < len(r) and _VALORES[r[i + 1]] > v else v
    return total


def para_romano(n: int) -> str:
    """Inverso de `de_romano` (para escrever itens expandidos de intervalo, RN-203)."""
    if n <= 0:
        raise ValueError(n)
    partes = []
    for valor, simbolo in _SIMBOLOS:
        q, n = divmod(n, valor)
        partes.append(simbolo * q)
    return "".join(partes)


def ano_completo(escrito: str, hoje: date) -> int:
    """RN-205: "aa" vira 20aa quando aa ≤ (ano atual mod 100); caso contrário, 19aa."""
    if len(escrito) != 2:
        return int(escrito)
    aa = int(escrito)
    return 2000 + aa if aa <= hoje.year % 100 else 1900 + aa


# --- Números escritos num trecho (trava da extração por LLM, RN-208) ---------------------------

_EXTENSO = {
    "um": 1, "uma": 1, "primeiro": 1, "primeira": 1,
    "dois": 2, "duas": 2, "segundo": 2, "segunda": 2,
    "tres": 3, "terceiro": 3, "terceira": 3,
    "quatro": 4, "quarto": 4, "quarta": 4,
    "cinco": 5, "quinto": 5, "quinta": 5,
    "seis": 6, "sexto": 6, "sexta": 6,
    "sete": 7, "setimo": 7, "setima": 7,
    "oito": 8, "oitavo": 8, "oitava": 8,
    "nove": 9, "nono": 9, "nona": 9,
    "dez": 10, "decimo": 10, "decima": 10,
    "onze": 11, "doze": 12, "treze": 13, "quatorze": 14, "catorze": 14, "quinze": 15,
    "dezesseis": 16, "dezessete": 17, "dezoito": 18, "dezenove": 19,
    "vinte": 20, "vigesimo": 20, "vigesima": 20,
    "trinta": 30, "trigesimo": 30, "trigesima": 30,
    "quarenta": 40, "quadragesimo": 40, "quadragesima": 40,
    "cinquenta": 50, "quinquagesimo": 50, "quinquagesima": 50,
    "sessenta": 60, "sexagesimo": 60, "sexagesima": 60,
    "setenta": 70, "septuagesimo": 70, "septuagesima": 70,
    "oitenta": 80, "octogesimo": 80, "octogesima": 80,
    "noventa": 90, "nonagesimo": 90, "nonagesima": 90,
    "cem": 100, "cento": 100, "centesimo": 100, "centesima": 100,
    "duzentos": 200, "ducentesimo": 200, "trezentos": 300, "trecentesimo": 300,
    "quatrocentos": 400, "quadringentesimo": 400, "quinhentos": 500, "quingentesimo": 500,
    "seiscentos": 600, "sexcentesimo": 600, "setecentos": 700, "septingentesimo": 700,
    "oitocentos": 800, "octingentesimo": 800, "novecentos": 900, "nongentesimo": 900,
}  # fmt: skip
_MIL = {"mil", "milesimo", "milesima"}
_PALAVRA = re.compile(r"\w+")


def numeros_escritos(original: str, dobrado: str) -> set[int]:
    """Números que aparecem num trecho: em algarismos (com ponto de milhar), em romanos
    maiúsculos e por extenso, cardinais ou ordinais ("mil e quinze", "vigésimo primeiro").
    `dobrado` é o trecho em minúsculas e sem acentos."""
    saida = {numero_legal(m[0]) for m in re.finditer(r"\d{1,3}(?:\.\d{3})+|\d+", dobrado)}
    for m in re.finditer(r"\b[IVXLCDM]+\b", original):
        n = de_romano(m[0])
        if n is not None:
            saida.add(n)
    total = atual = 0
    em_numero = False
    for m in _PALAVRA.finditer(dobrado):
        w = m[0]
        if w in _EXTENSO:
            atual += _EXTENSO[w]
            em_numero = True
        elif w in _MIL:
            total += (atual or 1) * 1000
            atual = 0
            em_numero = True
        elif w == "e" and em_numero:
            continue
        else:
            if em_numero:
                saida.add(total + atual)
            total = atual = 0
            em_numero = False
    if em_numero:
        saida.add(total + atual)
    return saida
