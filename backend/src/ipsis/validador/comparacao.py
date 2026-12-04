"""Comparação do texto citado com o texto oficial (RN-404) e similaridade do T5 (RN-402, 5c).

A comparação é por caracteres ("trecho contínuo"), depois da normalização da RN-404. Os rótulos
de dispositivo só aparecem no texto citado: na base, o rótulo fica em `Dispositivo.rotulo`, fora
do `texto`.
"""

import re
import unicodedata
from dataclasses import dataclass
from difflib import SequenceMatcher

_ASPAS = re.compile(r"[“”„‟«»\"]")
_APOSTROFOS = re.compile(r"[‘’‚‛]")
_TRAVESSOES = re.compile(r"[‐‑‒–—―−]")
_ESPACOS = re.compile(r"\s+")
_PONTUACAO_FINAL = ".,;:!?…"
# Anotações da fonte entre parênteses ("(Redação dada…)", "(Incluído…)", "(Revogado)", "(VETADO)").
_ANOTACAO = re.compile(
    r"\((?i:reda[çc][ãa]o\s+dada|inclu[íi]d[oa]|acrescid[oa]|revogad[oa]|vetad[oa]|renumerad[oa]"
    r"|suprimid[oa]|vide\b|vig[êe]ncia|regulamento|produ[çc][ãa]o\s+de\s+efeito)[^()]*\)"
)
_ROTULO = (
    r"(?:(?i:art(?:igo)?\.?)\s*\d[\d.]*\s*[ºo°]?(?:\s*-\s*[A-Z])?\s*[.:–—-]?"
    r"|§\s*\d+\s*[ºo°]?(?:-[A-Z])?\s*[.:–—-]?"
    r"|(?i:par[áa]grafo\s+[úu]nico)\s*[.:–—-]?"
    r"|[IVXLCDM]+(?:-[A-Z])?\s*[–—-]"
    r"|[a-z]\))"
)
# Rótulo no começo do texto citado ou depois de pontuação ("…; II – …").
_ROTULOS = re.compile(rf"(^|[;:.]\s+){_ROTULO}\s*")
_TOKEN = re.compile(r"\w+")


def _base(texto: str) -> str:
    t = unicodedata.normalize("NFC", texto)
    return _ANOTACAO.sub(" ", t)


def _unificar(texto: str) -> str:
    t = texto.lower()
    t = _ASPAS.sub('"', t)
    t = _APOSTROFOS.sub("'", t)
    t = _TRAVESSOES.sub("-", t)
    return _ESPACOS.sub(" ", t).strip()


def normalizar_oficial(texto: str) -> str:
    """RN-404: normalização de um texto da base (sem a pontuação final)."""
    return _unificar(_base(texto)).rstrip(_PONTUACAO_FINAL).strip()


def normalizar_peca(texto: str) -> str:
    """RN-404 para um pedaço do texto integral: mantém a pontuação final, que separa o texto do
    dispositivo do texto do filho seguinte."""
    return _unificar(_base(texto))


def normalizar_citado(texto: str) -> str:
    """RN-404: normalização do texto citado, com os rótulos de dispositivo retirados."""
    t = _base(texto).strip()
    t = _ASPAS.sub('"', t).strip('"').strip()
    anterior = None
    while anterior != t:
        anterior = t
        t = _ROTULOS.sub(lambda m: m[1], t)
    t = _unificar(t)
    return t.strip("\"' ").rstrip(_PONTUACAO_FINAL).strip().strip("\"' ").strip()


def contar_palavras(normalizado: str) -> int:
    """RN-404: palavras do texto citado já normalizado."""
    return len(normalizado.split())


@dataclass(frozen=True, slots=True)
class Semelhanca:
    """Melhor alinhamento do texto citado com um trecho do texto oficial."""

    razao: float  # 0 a 1
    inicio: int = 0  # posição do trecho alinhado no texto oficial (NFC)
    fim: int = 0


def similaridade(citado: str, oficial: str) -> Semelhanca:
    """RN-402, passo 5c (métrica registrada na seção 12).

    O texto citado é alinhado palavra a palavra, na ordem (Ratcliff/Obershelp, `difflib`), ao
    trecho do texto oficial que melhor se alinha a ele; o trecho vai da primeira à última
    palavra casada. Similaridade = M / max(palavras do citado, palavras do trecho), em que M é
    o número de palavras em comum: palavras inventadas e palavras omitidas baixam a nota.
    As palavras são comparadas depois da normalização da RN-404.
    """
    c = _TOKEN.findall(normalizar_citado(citado))
    texto = unicodedata.normalize("NFC", oficial)
    limpo = _ANOTACAO.sub(lambda m: " " * len(m[0]), texto).lower()
    tokens = list(_TOKEN.finditer(limpo))
    o = [t[0] for t in tokens]
    if not c or not o:
        return Semelhanca(0.0)
    largura = len(c) + 2
    posicoes: dict[str, list[int]] = {}
    for j, palavra in enumerate(c):
        posicoes.setdefault(palavra, []).append(j)
    inicios = sorted(
        {
            min(max(i - j, 0), max(len(o) - largura, 0))
            for i, palavra in enumerate(o)
            for j in posicoes.get(palavra, ())
        }
    )
    melhor = Semelhanca(0.0)
    for s in inicios:
        janela = o[s : s + largura]
        blocos = [
            b
            for b in SequenceMatcher(None, c, janela, autojunk=False).get_matching_blocks()
            if b.size
        ]
        if not blocos:
            continue
        m = sum(b.size for b in blocos)
        primeiro, ultimo = s + blocos[0].b, s + blocos[-1].b + blocos[-1].size - 1
        razao = m / max(len(c), ultimo - primeiro + 1)
        if razao > melhor.razao:
            melhor = Semelhanca(razao, tokens[primeiro].start(), tokens[ultimo].end())
    return melhor
