"""Do ID canônico (RN-303) à citação escrita, para o `novo` das correções (RN-502).

Forma descendente ("inciso LXXVIII do art. 5º da CF"), que a extração lê de volta ao mesmo ID.
"""

import re

from ipsis.citations.numeros import para_romano

_SEGMENTO = re.compile(r"(art|par|inc|ali|item)(\d+|unico|[a-z])([A-Z]?)$")
_FEMININOS = {"CF", "CLT", "LGPD"}
# O ID dos diplomas da RN-102 não é apelido da RN-110; a forma escrita usa um que é.
_ESCRITA = {"CC_1916": "CC/1916", "CPC_1973": "CPC/1973"}


def _numero(n: int) -> str:
    """RN-302: ordinal até o nono, cardinal com ponto de milhar depois."""
    return f"{n}º" if n < 10 else f"{n:,}".replace(",", ".")


def escrever_id(dispositivo_id: str) -> str:
    """RN-303 → forma escrita: "§ 4º do art. 745 do CPC"."""
    diploma, caminho = dispositivo_id.split(":", 1)
    partes: list[str] = []
    segmentos = caminho.split(".")
    for i, seg in enumerate(segmentos):
        if seg == "cpt":
            if i == len(segmentos) - 1:
                partes.append("caput")
            continue
        m = _SEGMENTO.match(seg)
        if m is None:
            raise ValueError(dispositivo_id)
        nivel, valor, letra = m[1], m[2], m[3]
        suf = f"-{letra}" if letra else ""
        if nivel == "art":
            partes.append(f"art. {_numero(int(valor))}{suf}")
        elif nivel == "par":
            partes.append(
                "parágrafo único" if valor == "unico" else f"§ {_numero(int(valor))}{suf}"
            )
        elif nivel == "inc":
            partes.append(f"inciso {para_romano(int(valor))}{suf}")
        elif nivel == "ali":
            partes.append(f"alínea {valor}")
        else:
            partes.append(f"item {int(valor)}")
    preposicao = "da" if diploma in _FEMININOS else "do"
    return " do ".join(reversed(partes)) + f" {preposicao} {_ESCRITA.get(diploma, diploma)}"
