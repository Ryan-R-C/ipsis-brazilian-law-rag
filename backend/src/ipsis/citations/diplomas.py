"""Menções a diploma no texto (RN-202, RN-207) e resolução do diploma (RN-110, RN-205, RN-301).

Três formas de menção:
- apelido do dicionário fechado (RN-110), comparado sem caixa e sem acentos;
- norma por tipo + número (+ ano): "Lei 8.078/90", "DL 5.452/43", "Lei Complementar nº 95/98";
- diploma fora do dicionário: nome de norma com maiúscula ("Decreto nº 9.580/2018", "Estatuto do
  Idoso") ou, junto de um dispositivo, uma sigla ("LINDB"). Não é resolvido (RN-402, passo 1d).
"""

import re
from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from ipsis.base.apelidos import APELIDOS, expressoes_do_diploma, normalizar_nome, resolver_apelido
from ipsis.base.diplomas_rn import diplomas_por_numero
from ipsis.citations.numeros import ano_completo
from ipsis.citations.texto import dobrar
from ipsis.domain import TipoDiploma


class TipoMencao(StrEnum):
    APELIDO = "APELIDO"
    NUMERO = "NUMERO"
    DESCONHECIDO = "DESCONHECIDO"


@dataclass(frozen=True, slots=True)
class Mencao:
    inicio: int
    fim: int
    tipo: TipoMencao


# --- Norma por número (sobre o texto dobrado) ---------------------------------------------------

_MESES = "janeiro|fevereiro|marco|abril|maio|junho|julho|agosto|setembro|outubro|novembro|dezembro"
_NORMA = re.compile(
    r"(?<![a-z0-9])(?P<tipo>lei\s+complementar|lc|decreto[\s-]+lei|del|dl|lei)\.?\s*"
    r"(?:n(?:[º°o]|\.\s*[º°o]?|ro\.?|umero)?\s*\.?\s*)?"
    r"(?P<num>\d{1,3}(?:\.\d{3})+|\d+)(?![\d.]\d)"
    r"(?:\s*/\s*(?P<aa>\d{4}|\d{2})(?!\d)"
    rf"|,?\s+de\s+(?:\d{{1,2}}\s?[º°o]?\s+de\s+(?:{_MESES})\s+de\s+)?(?P<ano>\d{{4}})(?!\d))?"
)
_TIPO_NORMA = {
    "lei": TipoDiploma.LEI,
    "lc": TipoDiploma.LEI_COMPLEMENTAR,
    "del": TipoDiploma.DECRETO_LEI,
    "dl": TipoDiploma.DECRETO_LEI,
}


def _tipo_norma(escrito: str) -> TipoDiploma:
    t = re.sub(r"[\s-]+", " ", escrito)
    if t == "lei complementar":
        return TipoDiploma.LEI_COMPLEMENTAR
    if t == "decreto lei":
        return TipoDiploma.DECRETO_LEI
    return _TIPO_NORMA[t]


# --- Apelidos (RN-110) ----------------------------------------------------------------------------

_APELIDO = re.compile(
    r"(?<![a-z0-9/])(?:"
    + "|".join(re.escape(a).replace(r"\ ", r"\s+") for a in sorted(APELIDOS, key=len, reverse=True))
    + r")(?![a-z0-9])"
)
# Apelidos em sigla na RN-110 ("CF", "CPC/15", "NCPC"): só valem escritos em maiúsculas.
_SIGLAS = frozenset(
    normalizar_nome(e)
    for d in set(APELIDOS.values())
    for e in expressoes_do_diploma(d)
    if e == e.upper()
)
# Apelido com ano ou número que o dicionário não tem ("CF/1988", "CPC de 1939"): fora dele.
_EXTENSAO = re.compile(r"\s*/\s*\d{2,4}(?!\d)|\s+de\s+\d{4}(?!\d)")
# Qualificador depois do nome, que o faz outro diploma ("Código Civil antigo", "Constituição
# paulista", "Código Penal militar"): fora do dicionário (RN-110; RN-402, passo 1d).
_QUALIFICADORES = (
    r"antig[oa]s?|anterior(?:es)?|revogad[oa]s?|velh[oa]s?|estadua(?:l|is)|municipa(?:l|is)"
    r"|distrita(?:l|is)|militar(?:es)?|estrangeir[oa]s?|brasileir[oa]s?|comentad[oa]s?"
    r"|frances[a]?|portugues[a]?|alema[o]?|italian[oa]|argentin[oa]|espanhol[a]?|ingles[a]?"
    r"|american[oa]|chilen[oa]|uruguai[oa]|japones[a]?|suic[oa]"
    r"|paulista|carioca|mineir[oa]|baian[oa]|gauch[oa]|pernambucan[oa]|goian[oa]|capixaba"
    r"|potiguar|paraiban[oa]|alagoan[oa]|sergipan[oa]|acrean[oa]|[a-z-]+ense"
)
_QUALIFICADOR = re.compile(rf"\s+(?:{_QUALIFICADORES})(?![a-z])")

# --- Nome de norma fora do dicionário -------------------------------------------------------------

_PALAVRA_CHAVE = re.compile(
    r"(?:lei\s+complementar|decreto[\s-]+lei|decreto|lei|medida\s+provisoria|emenda\s+constitucional"
    r"|resolucao|portaria|instrucao\s+normativa|estatuto|codigo|consolidacao|constituicao"
    r"|regimento|regulamento|convencao|tratado)(?![a-z])"
)
_NUMERO = r"(?:\d{1,3}(?:\.\d{3})+(?!\d)|\d+)"
_DISPOSITIVO_MAIUSCULO = r"(?:Art|Arts|Artigo|Artigos|Inciso|Incisos|Parágrafo|Alínea|Caput)\b"
# Sobre o original (a caixa importa nos nomes).
_CONTINUACAO = re.compile(
    rf"\s+n(?:º|°|o|\.)\s*º?\s*{_NUMERO}(?:\s*/\s*\d{{2,4}}(?!\d))?"
    rf"|\s+{_NUMERO}(?:\s*/\s*\d{{2,4}}(?!\d))?"
    rf"|,?\s+de\s+\d{{1,2}}\s?º?\s+de\s+(?:{_MESES.replace('marco', 'mar[cç]o')})\s+de\s+\d{{4}}"
    r"|,?\s+de\s+\d{4}(?!\d)"
    r"|(?:\s+(?:de|da|do|das|dos|e|à|às|ao|aos|para|sobre))*\s+"
    rf"(?!{_DISPOSITIVO_MAIUSCULO})[A-ZÀ-Ý][\wÀ-ÿ]*(?:-[\wÀ-ÿ]+)?"
)
_NOME_MAIUSCULO = re.compile(rf"(?!{_DISPOSITIVO_MAIUSCULO})[A-ZÀ-Ý][\wÀ-ÿ]*(?:-[\wÀ-ÿ]+)?")
# Complemento em minúsculas de "lei"/"código" junto de dispositivo ("da lei de licitações").
_COMPLEMENTO = re.compile(r"(?:\s+(?:de|da|do|das|dos|sobre))+\s+[\wÀ-ÿ]+")
_SIGLA = re.compile(r"[A-Z][A-Z0-9]{1,9}(?:/\d{2,4})?(?![\wÀ-ÿ])")
_SO_ROMANOS = re.compile(r"[IVXLCDM]+")


class LeitorDeDiploma:
    """Acha menções a diploma em uma posição do texto."""

    def __init__(self, dobrado: str, original: str) -> None:
        self.f = dobrado
        self.o = original

    def _continuar(self, fim: int, limite: int, *, complemento: bool = False) -> int:
        while True:
            c = _CONTINUACAO.match(self.o, fim, limite) or _QUALIFICADOR.match(self.f, fim, limite)
            if c is None and complemento:
                c = _COMPLEMENTO.match(self.o, fim, limite)
            if c is None:
                return fim
            fim = c.end()

    def mencao(
        self,
        p: int,
        limite: int,
        *,
        junto_de_dispositivo: bool,
        aceita_romano: bool = True,
        apos_preposicao: bool = False,
    ) -> Mencao | None:
        """A menção mais longa que começa em `p`.

        - Apelido em sigla ("CF", "CPC/15") só em maiúsculas: "cf." (confira) não é a CF.
        - Apelido por extenso solto (sem dispositivo) precisa de alguma maiúscula: "constituição"
          minúscula sozinha não é menção (decisão da etapa 4). Junto de dispositivo, qualquer caixa.
        - Apelido seguido de ano ou qualificador que o dicionário não tem fica fora dele.
        - Depois de "do/da" junto de um dispositivo, um nome com maiúscula ou "lei"/"código" com
          complemento ("da lei municipal nº 1.234/2010") é diploma fora do dicionário (passo 1d).
        """
        if p >= limite:
            return None  # nothing left: a reference at the end of the text has no statute after it
        if p > 0 and (self.f[p - 1].isalnum() or self.f[p - 1] == "/"):
            return None
        candidatos: list[Mencao] = []
        m = _NORMA.match(self.f, p, limite)
        if m:
            candidatos.append(Mencao(p, m.end(), TipoMencao.NUMERO))
        m = _APELIDO.match(self.f, p, limite)
        if m:
            escrito = self.o[p : m.end()]
            sigla = normalizar_nome(escrito) in _SIGLAS
            if (
                all(not c.isalpha() or c.isupper() for c in escrito)
                if sigla
                else junto_de_dispositivo or any(c.isupper() for c in escrito)
            ):
                e = _EXTENSAO.match(self.f, m.end(), limite) or _QUALIFICADOR.match(
                    self.f, m.end(), limite
                )
                if e:
                    fim = self._continuar(e.end(), limite)
                    candidatos.append(Mencao(p, fim, TipoMencao.DESCONHECIDO))
                else:
                    candidatos.append(Mencao(p, m.end(), TipoMencao.APELIDO))
        nome_livre = junto_de_dispositivo and apos_preposicao
        if self.o[p].isupper() or nome_livre:
            m = _PALAVRA_CHAVE.match(self.f, p, limite)
            if m:
                fim = self._continuar(m.end(), limite, complemento=nome_livre)
                if fim > m.end():
                    candidatos.append(Mencao(p, fim, TipoMencao.DESCONHECIDO))
        if nome_livre:
            m = _NOME_MAIUSCULO.match(self.o, p, limite)
            if m:
                candidatos.append(
                    Mencao(p, self._continuar(m.end(), limite), TipoMencao.DESCONHECIDO)
                )
        if junto_de_dispositivo and self.o[p].isupper():
            s = _SIGLA.match(self.o, p, limite)
            if s and (aceita_romano or not _SO_ROMANOS.fullmatch(s[0])):
                candidatos.append(Mencao(p, s.end(), TipoMencao.DESCONHECIDO))
        if not candidatos:
            return None
        # A mais longa; no empate, a ordem acima (número, apelido, nome, sigla).
        return max(candidatos, key=lambda c: c.fim)


# --- Resolução (RN-301) ---------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class NormaEscrita:
    """Norma identificada por tipo + número (+ ano), como escrita (RN-301; RN-402, passo 1)."""

    tipo: TipoDiploma
    numero: int
    ano: int | None


@dataclass(frozen=True, slots=True)
class DiplomaResolvido:
    diploma_id: str | None = None
    norma: NormaEscrita | None = None
    apelido_desconhecido: bool = False
    diplomas_possiveis: tuple[str, ...] = ()


def resolver_diploma(escrito: str | None, hoje: date) -> DiplomaResolvido:
    """RN-301: pelo dicionário (RN-110) ou por tipo + número + ano.

    Sem ano, resolve só quando tipo e número casam com exatamente um diploma das RN-101/102
    (decisão da etapa 4); senão fica a norma, com os diplomas possíveis (RN-402, passo 1e).
    """
    if escrito is None:
        return DiplomaResolvido()
    f = dobrar(escrito.strip())
    m = _NORMA.fullmatch(f)
    if m:
        ano_escrito = m["aa"] or m["ano"]
        norma = NormaEscrita(
            _tipo_norma(m["tipo"]),
            int(m["num"].replace(".", "")),
            ano_completo(ano_escrito, hoje) if ano_escrito else None,
        )
        ids = diplomas_por_numero(norma.tipo, norma.numero, norma.ano)
        if len(ids) == 1:
            return DiplomaResolvido(diploma_id=ids[0])
        return DiplomaResolvido(norma=norma, diplomas_possiveis=tuple(ids))
    diploma_id = resolver_apelido(escrito)
    if diploma_id is not None:
        return DiplomaResolvido(diploma_id=diploma_id)
    return DiplomaResolvido(apelido_desconhecido=True)
