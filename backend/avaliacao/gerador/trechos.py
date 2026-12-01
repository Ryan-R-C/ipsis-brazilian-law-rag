"""Índice da base para o gerador: árvore, texto integral e escolha de trecho citado único.

A unicidade usa uma normalização mais agressiva que a da RN-404 (sem acentos e sem nenhuma
pontuação), sobre o texto integral em ordem da base. Como apagar caracteres preserva a relação
"é trecho contínuo de", um trecho que aparece uma só vez aqui também aparece uma só vez pela
RN-404, e o rótulo-ouro não depende de detalhes da normalização do validador.
"""

import random
import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from ipsis.base.apelidos import APELIDOS
from ipsis.base.arquivos import ler_blocos, ler_diplomas, ler_dispositivos
from ipsis.dominio import Dispositivo, StatusDispositivo

_NAO_ALFANUM = re.compile(r"[^0-9a-zº°ª]+")
_PALAVRA = re.compile(r"\S+")
_ASPAS = set("\"'“”‘’«»()")
_PONTUACAO_FINAL = ".,;:–—-"

# RN-201: indícios de citação. Um trecho citado com eles viraria outra citação no parágrafo.
_INDICIOS = {
    "art",
    "arts",
    "artigo",
    "artigos",
    "inciso",
    "incisos",
    "alinea",
    "alineas",
    "paragrafo",
    "paragrafos",
    "lei",
    "leis",
    "decreto",
    "codigo",
    "constituicao",
    "emenda",
    "caput",
}


def normalizar_forte(texto: str) -> str:
    """Normalização agressiva: sem acentos, minúsculas, só letras e dígitos separados por espaço."""
    sem_acento = "".join(
        c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn"
    )
    return _NAO_ALFANUM.sub(" ", sem_acento.casefold()).strip()


_APELIDOS_FORTES = {normalizar_forte(a) for a in APELIDOS}


def numero_do_artigo(id_: str) -> int:
    """Número do artigo no ID canônico (RN-303), sem o sufixo de letra."""
    m = re.match(r"art(\d+)", id_.split(":", 1)[1])
    if m is None:
        raise ValueError(id_)
    return int(m[1])


def trecho_aceitavel(texto: str) -> bool:
    """Trecho citado sem aspas, parênteses, dígitos nem indício de citação (RN-201)."""
    return not (
        _ASPAS & set(texto) or any(c.isdigit() for c in texto) or tem_indicio_de_citacao(texto)
    )


def tem_indicio_de_citacao(texto: str) -> bool:
    """RN-201: palavra indicativa, "§" ou nome de diploma (RN-110)."""
    if "§" in texto:
        return True
    forte = f" {normalizar_forte(texto)} "
    if _INDICIOS & set(forte.split()):
        return True
    return any(f" {a} " in forte for a in _APELIDOS_FORTES)


@dataclass
class IndiceBase:
    """Dispositivos da base, em pré-ordem, com o corpus normalizado para busca de trechos."""

    dispositivos: dict[str, Dispositivo]
    filhos: dict[str | None, list[str]]
    diplomas: list[str]
    diplomas_revogados: set[str]
    corpus: str = ""
    spans: dict[str, tuple[int, int]] = field(default_factory=dict)

    @classmethod
    def carregar(cls, dir_base: Path) -> "IndiceBase":
        diplomas = ler_diplomas(dir_base)
        disps: list[Dispositivo] = []
        textos_blocos: list[str] = []
        for d in diplomas:
            disps.extend(ler_dispositivos(dir_base, d.id))
            textos_blocos.extend(b.texto for b in ler_blocos(dir_base, d.id))
        return cls.montar(
            disps,
            [d.id for d in diplomas],
            {d.id for d in diplomas if d.revogado},
            textos_blocos,
        )

    @classmethod
    def montar(
        cls,
        dispositivos: list[Dispositivo],
        diplomas: list[str],
        diplomas_revogados: set[str] | None = None,
        textos_blocos: list[str] | None = None,
    ) -> "IndiceBase":
        por_id = {d.id: d for d in dispositivos}
        filhos: dict[str | None, list[str]] = defaultdict(list)
        for d in sorted(dispositivos, key=lambda x: (x.diploma_id, x.ordem)):
            filhos[d.pai_id].append(d.id)
        indice = cls(por_id, dict(filhos), list(diplomas), set(diplomas_revogados or ()))
        indice._montar_corpus(textos_blocos or [])
        return indice

    def _montar_corpus(self, textos_blocos: list[str]) -> None:
        """Pré-ordem por diploma (RN-404: texto próprio seguido dos descendentes, na ordem)."""
        partes: list[str] = []
        pos = 0

        def anexar(texto: str, sep: str) -> int:
            nonlocal pos
            if partes:
                partes.append(sep)
                pos += len(sep)
            inicio = pos
            partes.append(texto)
            pos += len(texto)
            return inicio

        for diploma in self.diplomas:
            raizes = [i for i in self.filhos.get(None, []) if i.split(":")[0] == diploma]
            sep = "\n"  # um trecho nunca atravessa diplomas
            pilha = list(reversed(raizes))
            while pilha:
                id_ = pilha.pop()
                forte = normalizar_forte(self.dispositivos[id_].texto)
                inicio = anexar(forte, sep)
                self.spans[id_] = (inicio, inicio + len(forte))
                sep = " "
                pilha.extend(reversed(self.filhos.get(id_, [])))
        for texto in textos_blocos:
            anexar(normalizar_forte(texto), "\n")
        self.corpus = "".join(partes)

    # --- consultas -------------------------------------------------------------------------

    def ascendentes(self, id_: str) -> list[str]:
        resultado = []
        pai = self.dispositivos[id_].pai_id
        while pai is not None:
            resultado.append(pai)
            pai = self.dispositivos[pai].pai_id
        return resultado

    def vigente_na_linha(self, id_: str) -> bool:
        """O dispositivo e todos os ascendentes estão vigentes."""
        return all(
            self.dispositivos[i].status is StatusDispositivo.VIGENTE
            for i in [id_, *self.ascendentes(id_)]
        )

    def descendentes(self, id_: str) -> list[str]:
        resultado: list[str] = []
        pilha = list(reversed(self.filhos.get(id_, [])))
        while pilha:
            i = pilha.pop()
            resultado.append(i)
            pilha.extend(reversed(self.filhos.get(i, [])))
        return resultado

    def artigos(self, diploma: str) -> list[str]:
        return [i for i in self.filhos.get(None, []) if i.split(":")[0] == diploma]

    def ultimo_numero_de_artigo(self, diploma: str) -> int:
        return max(numero_do_artigo(i) for i in self.artigos(diploma))

    def ocorre(self, texto: str) -> bool:
        """O texto (já normalizado forte) aparece em algum lugar da base, blocos incluídos."""
        return texto in self.corpus

    def unico_em(self, forte: str, id_: str) -> bool:
        """O trecho aparece uma única vez na base, dentro do texto próprio de `id_`."""
        primeira = self.corpus.find(forte)
        if primeira < 0 or self.corpus.find(forte, primeira + 1) >= 0:
            return False
        inicio, fim = self.spans[id_]
        return inicio <= primeira and primeira + len(forte) <= fim

    def trecho_unico(
        self, id_: str, rng: random.Random, min_palavras: int, max_palavras: int
    ) -> str | None:
        """Escolhe um trecho do texto próprio do dispositivo que aparece uma só vez na base.

        O trecho tem de `min_palavras` a `max_palavras` palavras, sem aspas, parênteses nem
        indício de citação (RN-201), e sem pontuação no fim.
        """
        texto = self.dispositivos[id_].texto
        palavras = list(_PALAVRA.finditer(texto))
        if len(palavras) < min_palavras:
            return None
        tamanhos = list(range(min_palavras, min(max_palavras, len(palavras)) + 1))
        rng.shuffle(tamanhos)
        for tamanho in tamanhos[:3]:
            inicios = list(range(len(palavras) - tamanho + 1))
            rng.shuffle(inicios)
            for i in inicios:
                bruto = texto[palavras[i].start() : palavras[i + tamanho - 1].end()]
                bruto = bruto.rstrip(_PONTUACAO_FINAL).rstrip()
                if not trecho_aceitavel(bruto):
                    continue
                forte = normalizar_forte(bruto)
                if len(forte.split()) < min_palavras:
                    continue
                if self.unico_em(forte, id_):
                    return bruto
        return None
