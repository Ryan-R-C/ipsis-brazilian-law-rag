"""Adaptador do HTML compilado do Planalto (etapa 2b).

Converte a página compilada de um diploma nos dispositivos da base: RN-102, RN-103 (conferência
da epígrafe), RN-105 (granularidade e blocos de alteração), RN-106 (status), RN-107 (última
alteração) e RN-303 (ID canônico).

Decisões da etapa 2b (03/12/2026, com o usuário):
- Fonte do texto: o HTML do Planalto, baixado pelo usuário e versionado em `dados/fontes/`
  (o Planalto recusa conexão a partir da nuvem). URN, tipo, número e data vêm dos metadados do
  normas.leg.br (RN-103) e são conferidos também contra a epígrafe do HTML.
- O arquivo não declara charset: a decodificação é cp1252, estrita.
- O mesmo rótulo aparece mais de uma vez (redação antiga riscada, nova em seguida): vale a última
  ocorrência. Nos diplomas vigentes, o texto riscado é ignorado. Nos revogados (RN-102), o
  diploma inteiro está riscado: o risco é ignorado e vale a última ocorrência de cada rótulo.

Regras de implementação (fora das RN, registradas em `docs/memoria/etapa-2b.md`):
- A página é lida como uma sequência de linhas (quebra em <p>, <br>, <div>, células de tabela).
  O que vem antes do art. 1º e depois da assinatura ("Brasília, …") não é dispositivo.
- Linha que começa com "Pena" completa o texto do dispositivo anterior (é parte dele).
- Linha de anotação solta ("(Incluído pela …)") vale para o dispositivo anterior; depois de
  um título de hierarquia, vale para o título e é ignorada.
- Linhas sem rótulo restantes (títulos de hierarquia, epígrafes, tabelas) não entram na base e
  são contadas no relatório.
- Bloco de alteração: linhas que abrem com aspas até a linha que as fecha (RN-105 v1.4).
- Artigos fora de ordem e rótulos que o adaptador não reconhece viram erro no relatório.
"""

import re
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date
from html.parser import HTMLParser

from ipsis.dominio import (
    BlocoAlteracao,
    Dispositivo,
    NivelDispositivo,
    StatusDispositivo,
    TipoDiploma,
)
from ipsis.ingestao.arvore_normas import (
    MetadadosDivergentes,
    MetadadosFonte,
    RelatorioIngestao,
    ResultadoConversao,
    romano_para_int,
)
from ipsis.ingestao.catalogo import EntradaCatalogo

CODIFICACAO = "cp1252"

# --- Tokenização ----------------------------------------------------------------------------

_QUEBRAS = {
    "p",
    "br",
    "div",
    "td",
    "th",
    "tr",
    "table",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "center",
    "blockquote",
}
_RISCO = {"strike", "s", "del"}
_VAZIOS = {"br", "img", "meta", "link", "hr", "input", "col", "area", "base", "wbr"}
_IGNORADOS = {"script", "style", "title", "head"}


@dataclass(frozen=True, slots=True)
class Linha:
    """Uma linha da página, em trechos com a marcação de texto riscado."""

    trechos: tuple[tuple[str, bool], ...]

    @staticmethod
    def _juntar(partes: Iterator[str]) -> str:
        return re.sub(r"\s+", " ", "".join(partes)).strip()

    @property
    def vivo(self) -> str:
        return self._juntar(t for t, riscado in self.trechos if not riscado)

    @property
    def riscado(self) -> str:
        return self._juntar(t for t, riscado in self.trechos if riscado)

    @property
    def completo(self) -> str:
        return self._juntar(t for t, _ in self.trechos)


class _Tokenizador(HTMLParser):
    """Divide a página em linhas sem depender da árvore HTML.

    As páginas do Planalto têm marcação quebrada (ex.: `</html>` no meio do texto); um parser de
    árvore descarta o que vem depois. Aqui só importam as quebras de linha e o risco.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.linhas: list[Linha] = []
        self._pilha: list[tuple[str, bool]] = []
        self._atual: list[tuple[str, bool]] = []
        self._ignorando = 0

    def _quebrar(self) -> None:
        if self._atual:
            self.linhas.append(Linha(tuple(self._atual)))
            self._atual = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _IGNORADOS:
            self._ignorando += 1
            return
        if tag in _QUEBRAS:
            self._quebrar()
        if tag in _VAZIOS:
            return
        estilo = (dict(attrs).get("style") or "").lower().replace(" ", "")
        self._pilha.append((tag, tag in _RISCO or "line-through" in estilo))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _QUEBRAS:
            self._quebrar()

    def handle_endtag(self, tag: str) -> None:
        if tag in _IGNORADOS:
            self._ignorando = max(0, self._ignorando - 1)
            return
        if tag in _QUEBRAS:
            self._quebrar()
        for i in range(len(self._pilha) - 1, -1, -1):
            if self._pilha[i][0] == tag:
                del self._pilha[i:]
                break

    def handle_data(self, data: str) -> None:
        if self._ignorando:
            return
        self._atual.append((data, any(r for _, r in self._pilha)))


def decodificar(conteudo: bytes) -> str:
    """A página não declara charset; o Planalto usa windows-1252. Byte inválido é erro."""
    return conteudo.decode(CODIFICACAO, errors="strict")


def linhas_da_pagina(texto_html: str) -> list[Linha]:
    tok = _Tokenizador()
    tok.feed(texto_html)
    tok.close()
    tok._quebrar()
    return [linha for linha in tok.linhas if linha.completo]


# --- Rótulos (RN-303) -----------------------------------------------------------------------

_ORD = r"(?:\s*\.?\s*[º°ª]|\s*o\b)?"  # "1º", "1°", "4.°" e "6 o" (ordinal em <sup> separado)
# Sufixo colado ao hífen ("5º-A", "§ 1 o -A") ou ao número ("Art. 401A", CLT); "Art. 557 - O
# relator" não tem sufixo.
_SUF = r"(?:\s*-([A-Z]{1,2})\b|(?<=\d)([A-Z]{1,2})\b)?"
_SEP = r"\s*[.:\-–—]?\s*"
_ROTULOS: tuple[tuple[NivelDispositivo, re.Pattern[str]], ...] = (
    (
        NivelDispositivo.ARTIGO,
        re.compile(
            r"^Art(?:igo)?\.?\s*(?:\.\s*)?(\d{1,3}(?:\.\d{3})+|\d+)(?![\d.]\d)" + _ORD + _SUF + _SEP
        ),
    ),
    (
        NivelDispositivo.PARAGRAFO,
        re.compile(r"^(?:§\.?\s*(\d+)" + _ORD + _SUF + r"|(?i:par[áa]grafo\s+[úu]nico))" + _SEP),
    ),
    (
        NivelDispositivo.INCISO,
        re.compile(r"^([IVXLCDM]+)" + _SUF + r"\s*(?:[-–—]|\.(?=\s)|\.(?=[A-ZÀ-Ý]))\s*"),
    ),
    (NivelDispositivo.ALINEA, re.compile(r"^([a-z])" + _SUF + r"\s*\)\s*")),
    (NivelDispositivo.ITEM, re.compile(r"^(\d+)" + _SUF + r"\s*[.)\-–—]\s+")),
)


@dataclass(frozen=True, slots=True)
class Rotulo:
    nivel: NivelDispositivo
    segmento: str
    ordem: tuple[int, str]  # para conferir a sequência dos artigos
    rotulo: str
    resto: str


def ler_rotulo(texto: str) -> Rotulo | None:
    """RN-303: nível, segmento do ID canônico e o texto depois do rótulo."""
    for nivel, padrao in _ROTULOS:
        m = padrao.match(texto)
        if not m:
            continue
        rotulo, resto = texto[: m.end()].strip(), texto[m.end() :]
        sufixo = next((g for g in m.groups()[1:] if g), "").upper()
        if nivel is NivelDispositivo.ARTIGO:
            n = int(m.group(1).replace(".", ""))
            return Rotulo(nivel, f"art{n}{sufixo}", (n, sufixo), rotulo, resto)
        if nivel is NivelDispositivo.PARAGRAFO:
            if m.group(1) is None:
                return Rotulo(nivel, "parunico", (0, ""), rotulo, resto)
            n = int(m.group(1))
            return Rotulo(nivel, f"par{n}{sufixo}", (n, sufixo), rotulo, resto)
        if nivel is NivelDispositivo.INCISO:
            n_rom = romano_para_int(m.group(1))
            if n_rom is None:
                return None
            return Rotulo(nivel, f"inc{n_rom}{sufixo}", (n_rom, sufixo), rotulo, resto)
        if nivel is NivelDispositivo.ALINEA:
            letra = m.group(1)
            return Rotulo(nivel, f"ali{letra}{sufixo}", (ord(letra), sufixo), rotulo, resto)
        n = int(m.group(1))
        return Rotulo(nivel, f"item{n}{sufixo}", (n, sufixo), rotulo, resto)
    return None


_PAIS: dict[NivelDispositivo, set[NivelDispositivo]] = {
    NivelDispositivo.PARAGRAFO: {NivelDispositivo.ARTIGO},
    NivelDispositivo.INCISO: {NivelDispositivo.ARTIGO, NivelDispositivo.PARAGRAFO},
    NivelDispositivo.ALINEA: {
        NivelDispositivo.ARTIGO,
        NivelDispositivo.PARAGRAFO,
        NivelDispositivo.INCISO,
    },
    NivelDispositivo.ITEM: {NivelDispositivo.INCISO, NivelDispositivo.ALINEA},
}

# --- Anotações (RN-106 e RN-107) --------------------------------------------------------------

_VERBOS_ALTERACAO = (
    r"Reda[çc][ãa]o\s+dada|Reda[çc][ãa]o(?=\s+pel)|Inclu[íi]d[oa]|Acrescid[oa]|Acrescentad[oa]|Restabelecid[oa]"
    r"|Express[ãa]o\s+substitu[íi]da"
)
_VERBOS_REVOGACAO = r"Revogad[oa]s?|Suprimid[oa]s?|Eliminad[oa]s?"
# Retificação: a RN-107 manda valer a norma retificada (aqui, o próprio diploma), caso que ela
# não define; num dispositivo, vira erro.
_VERBOS_RETIFICACAO = r"Corrigid[oa]|Retificad[oa]"
# "Redação restabelecida pelo …": a página não diz que norma deu a redação restaurada (RN-107);
# só vale com regra na tabela fechada `RESTAURACOES` (ver `_Conversor._restauracao`).
_VERBOS_RESTAURACAO = r"Reda[çc][ãa]o\s+restabelecida|Reda[çc][ãa]o\s+restaurada"
_VERBOS_NEUTROS = (
    r"Vide|Vig[êe]ncia|Regulamento|Regulamenta[çc][ãa]o|Renumerad[oa]|Produ[çc][ãa]o\s+de"
    r"|Promulga[çc][ãa]o|Execu[çc][ãa]o|Efic[áa]cia|Revigorad[oa]|Mantid[oa]"
)
_ANOTACAO = re.compile(
    # "(Capítulo acrescentado pela …)", "(Inciso X renumerado pela …)": o nome vem antes.
    r"\(\s*(?:(?:Cap[íi]tulo|Se[çc][ãa]o|Subse[çc][ãa]o|T[íi]tulo|Livro|Parte|Inciso|Al[íi]nea"
    r"|Artigo|Par[áa]grafo|Item)(?:\s+[\w.º°-]+)?\s+)?(?P<verbo>"
    + "|".join(
        (
            _VERBOS_RESTAURACAO,
            _VERBOS_ALTERACAO,
            _VERBOS_REVOGACAO,
            _VERBOS_RETIFICACAO,
            _VERBOS_NEUTROS,
        )
    )
    + r")\b(?P<resto>[^()]*(?:\([^()]*\)[^()]*)*)\)",
    re.IGNORECASE,
)
_SUSPEITA = re.compile(
    r"\([^()]*\bpel[oa]s?\s+(?:Lei|Decreto|Medida|Emenda|Constitui)[^()]*\)", re.IGNORECASE
)
_VETADO = re.compile(r"^\(?\s*vetad[oa]s?\s*\)?\s*[.;,”\"]*$", re.IGNORECASE)
# Marca de revogação: entre parênteses, ou a palavra sozinha / seguida da norma. "Revogado o
# livramento, …" (CP, art. 88) é texto de lei, não marca.
_REVOGADO = re.compile(
    r"^(?:\(\s*(?:revogad|suprimid|eliminad)[oa]s?\b"
    r"|(?:revogad|suprimid|eliminad)[oa]s?\b\s*(?:pel[oa]s?\b|[.;,]*$))",
    re.IGNORECASE,
)
# "(Revogado)", "(VETADO)": marca de status sem norma; fica no texto, como na árvore.
_MARCA_NUA = re.compile(r"^\(\s*(?:revogad|vetad|suprimid|eliminad)[oa]s?\s*\)$", re.IGNORECASE)
_MESES = {
    m: i
    for i, m in enumerate(
        (
            "janeiro",
            "fevereiro",
            "março",
            "abril",
            "maio",
            "junho",
            "julho",
            "agosto",
            "setembro",
            "outubro",
            "novembro",
            "dezembro",
        ),
        1,
    )
}
# "de 21.3.1995"; "de 1º.10.1973" (ordinal no primeiro dia do mês); ", 11.10.1945" (sem o "de",
# só com o ano em quatro dígitos).
_DATA_PONTOS = re.compile(
    r"(?:\bde\s+(\d{1,2})[º°o]?\s*\.\s*(\d{1,2})\s*\.\s*(\d{2,4})"
    r"|,\s*(\d{1,2})[º°o]?\.(\d{1,2})\.(\d{4}))\b"
)
_DATA_EXTENSO = re.compile(r"\bde\s+(\d{1,2})[º°o]?\s+de\s+([a-zç]+)\s+de\s+(\d{4})\b", re.I)
_ANO = re.compile(r"\bde\s+(\d{4})\b")


@dataclass(frozen=True, slots=True)
class Anotacao:
    verbo: str
    norma: str  # o que vem depois de "pela"/"pelo", sem a data
    texto: str  # a anotação inteira, como na fonte
    data: date | None
    ano: int | None


def _ano4(a: str) -> int:
    n = int(a)
    return n if n >= 100 else (1900 + n if n > 30 else 2000 + n)


def _data_anotacao(texto: str) -> tuple[date | None, int | None]:
    m = _DATA_PONTOS.search(texto)
    if m:
        dia, mes, ano = (m.group(1), m.group(2), m.group(3)) if m.group(1) else m.group(4, 5, 6)
        try:
            d = date(_ano4(ano), int(mes), int(dia))
        except ValueError:
            return None, None
        return d, d.year
    m = _DATA_EXTENSO.search(texto)
    if m and m.group(2).lower() in _MESES:
        d = date(int(m.group(3)), _MESES[m.group(2).lower()], int(m.group(1)))
        return d, d.year
    m = _ANO.search(texto)
    return None, (int(m.group(1)) if m else None)


def ler_anotacoes(texto: str) -> tuple[str, list[Anotacao]]:
    """Separa do texto as anotações da fonte ("(Redação dada pela Lei nº …)", "(Vide …)")."""
    anotacoes = []
    for m in _ANOTACAO.finditer(texto):
        bruto = re.sub(r"\s+", " ", m.group(0)).strip()
        if _MARCA_NUA.match(bruto):
            continue
        resto = m.group("resto")
        n = re.search(r"\bpel[oa]s?\s+(.+)$", resto, re.IGNORECASE | re.S)
        # Sem "pela" ("Redação dada Decreto-lei nº …"): a norma é o que vem depois do verbo.
        norma = n.group(1).strip() if n else resto.strip()
        norma = re.sub(r",?\s+de\s+(?:\d.*|\d{4}).*$", "", norma).strip() if norma else ""
        data, ano = _data_anotacao(resto)
        anotacoes.append(Anotacao(m.group("verbo"), norma, bruto, data, ano))
    sem = re.sub(
        r"\s+",
        " ",
        _ANOTACAO.sub(lambda m: m.group(0) if _MARCA_NUA.match(m.group(0)) else " ", texto),
    ).strip()
    # Anotação sem o parêntese de fechamento no fim da linha (erro da fonte).
    aberta = _ANOTACAO.search(sem + ")")
    if aberta and aberta.end() == len(sem) + 1 and sem.rfind("(") == aberta.start():
        sem_aberta, extra = ler_anotacoes(sem + ")")
        return sem_aberta, anotacoes + extra
    return sem, anotacoes


def _tipo(a: Anotacao) -> str:
    if re.match(_VERBOS_ALTERACAO, a.verbo, re.I):
        return "alteracao"
    if re.match(r"Renumerad", a.verbo, re.I) and re.search(r"nova\s+reda", a.texto, re.I):
        # RN-107: renumeração não é alteração, mas "com nova redação" é.
        return "alteracao"
    if re.match(_VERBOS_REVOGACAO, a.verbo, re.I):
        return "revogacao"
    if re.match(_VERBOS_RETIFICACAO, a.verbo, re.I):
        return "retificacao"
    if re.match(_VERBOS_RESTAURACAO, a.verbo, re.I):
        return "restauracao"
    return "neutra"


def _norma_com_data(a: Anotacao) -> str:
    """Nome da norma como na fonte, com a data (ex.: "Lei nº 9.008, de 21.3.1995")."""
    m = re.search(r"\bpel[oa]s?\s+(.+?)\s*\)?$", a.texto, re.IGNORECASE)
    if m:
        return m.group(1).rstrip(")").strip()
    m = re.search(r"^\(\s*" + re.escape(a.verbo) + r"\s+(.+?)\s*\)?$", a.texto, re.IGNORECASE)
    return m.group(1).rstrip(")").strip() if m else a.norma


# RN-107: data pelo LexML quando a fonte só traz o ano. Recebe (tipo na URN, número, ano).
DatasLexml = Callable[[str, str, int], "date | None"]
# Só a forma simples "Tipo nº N, de AAAA" (com as grafias irregulares da fonte: "Leinº",
# "Lei 12.550. de"): anotação com mais de uma norma não é consultada.
_NORMA_SO_ANO = re.compile(
    r"^(?:pel[oa]s?\s+)?"
    r"(?P<tipo>Lei\s+Complementar|Lcp|Lei|Decreto[-\s]?lei|Medida\s+provis[óo]ria)"
    r"\s*(?:n[º°o]\.?)?\s*(?P<num>\d{1,3}(?:\.?\d{3})*(?:-\d+)?)\s*[,.]?\s+de\s+(?P<ano>\d{4})\.?$",
    re.IGNORECASE,
)
_TIPO_URN = {
    "lei complementar": "lei.complementar",
    "lcp": "lei.complementar",
    "lei": "lei",
    "decreto-lei": "decreto.lei",
    "decreto lei": "decreto.lei",
    "decretolei": "decreto.lei",
    "medida provisória": "medida.provisoria",
    "medida provisoria": "medida.provisoria",
}


def norma_para_lexml(norma: str) -> tuple[str, str, int] | None:
    """(tipo na URN, número, ano) da norma alteradora escrita só com o ano, ou None."""
    m = _NORMA_SO_ANO.match(norma)
    if m is None:
        return None
    tipo = _TIPO_URN.get(re.sub(r"\s+", " ", m["tipo"]).casefold())
    return (tipo, m["num"].replace(".", ""), int(m["ano"])) if tipo else None


def limpar(texto: str) -> str:
    """Espaços normalizados; sem espaço antes de pontuação (vem da formatação da página)."""
    t = re.sub(r"\s+", " ", texto).strip()
    t = re.sub(r"\s+([,.;:)])", r"\1", t)
    return re.sub(r"([(])\s+", r"\1", t)


# --- Metadados (RN-103) -----------------------------------------------------------------------

_TIPOS_URN = {
    "constituicao": TipoDiploma.CONSTITUICAO,
    "lei": TipoDiploma.LEI,
    "lei.complementar": TipoDiploma.LEI_COMPLEMENTAR,
    "decreto.lei": TipoDiploma.DECRETO_LEI,
}
_EPIGRAFE = re.compile(
    r"^(LEI|DECRETO-LEI|DECRETO\s+LEI|LEI\s+COMPLEMENTAR)\s+N\s*[ºo°]?\.?\s*([\d.]+)\s*,?\s*"
    r"DE\s+(\d{1,2})[º°o]?\s+DE\s+([A-ZÇ]+)\s+DE\s+(\d{4})",
    re.IGNORECASE,
)
_TIPOS_EPIGRAFE = {
    "LEI": TipoDiploma.LEI,
    "DECRETO-LEI": TipoDiploma.DECRETO_LEI,
    "DECRETO LEI": TipoDiploma.DECRETO_LEI,
    "LEI COMPLEMENTAR": TipoDiploma.LEI_COMPLEMENTAR,
}


def metadados_normas(bruto: dict[str, object]) -> MetadadosFonte:
    """RN-103: URN, tipo, número, data e situação dos metadados do normas.leg.br.

    O tipo sai do segmento da URN: para os revogados, a fonte traz `legislationType` como texto
    ("Lei Ordinária"), não como URN do tipo.
    """
    urn = str(bruto["legislationIdentifier"])
    m = re.match(r"^urn:lex:br:federal:([a-z.]+):(\d{4}-\d{2}-\d{2});(\d+)$", urn)
    if not m:
        raise MetadadosDivergentes(f"URN fora do padrão esperado: {urn!r}")
    tipo = _TIPOS_URN.get(m.group(1))
    return MetadadosFonte(
        urn=urn,
        tipo=tipo,
        numero=int(m.group(3)) if tipo is not TipoDiploma.CONSTITUICAO else None,
        data=date.fromisoformat(str(bruto["legislationDate"])),
        revogado=bruto.get("legislationLegalForce") == "NotInForce",
        nome=str(bruto.get("headline") or bruto.get("name") or ""),
    )


def conferir_epigrafe(linhas: list[Linha], entrada: EntradaCatalogo) -> None:
    """RN-103: a epígrafe da página ("LEI Nº …, DE … DE … DE …") confere com o catálogo."""
    for linha in linhas[:80]:
        m = _EPIGRAFE.match(linha.completo)
        if not m:
            continue
        tipo = _TIPOS_EPIGRAFE.get(re.sub(r"\s+", " ", m.group(1).upper()))
        numero = int(m.group(2).replace(".", ""))
        mes = _MESES.get(m.group(4).lower())
        data = date(int(m.group(5)), mes, int(m.group(3))) if mes else None
        dif = [
            f"{c}: catálogo={e!r}, epígrafe={o!r}"
            for c, e, o in (
                ("tipo", entrada.tipo, tipo),
                ("numero", entrada.numero, numero),
                ("data", entrada.data, data),
            )
            if e != o
        ]
        if dif:
            raise MetadadosDivergentes(f"{entrada.id}: " + "; ".join(dif))
        return
    raise MetadadosDivergentes(f"{entrada.id}: epígrafe não encontrada na página")


# --- Conversão --------------------------------------------------------------------------------

# "Il -", "Vl -", "VlIl -": "l" no lugar de "I" no numeral do inciso (erro de digitação da página).
_ROMANO_COM_L = re.compile(r"^([IVX]*l[IVXl]*)(?=\s*[-–—])")
# "Art. 359-M-A." (CP): sufixo duplo, que a RN-303 não define (`art{n}{LETRA?}`).
_SUFIXO_DUPLO = re.compile(r"^Art(?:igo)?\.?\s*\d[\d.]*\s*[º°]?\s*-\s*[A-Z]{1,2}-[A-Z]{1,2}\b\.?")
# Linha com cara de rótulo: se o adaptador não a lê, um dispositivo ficaria fora da base.
_CARA_DE_ROTULO = re.compile(
    r"^(?:Art(?:igo)?s?\b|§|Paragrapho\b|Par[áa]grafo\s*\.|[IVXl]{2,7}\s+\S|[IVX]{1,7}\s+[a-zà-ú]"
    r"|[IVXLCl]{1,7}\s*[-–—]|[IVX](?:\s[IVX])+\s*[-–—]|\d+\s*[º°]\s)"
)
_RANK = {
    NivelDispositivo.ARTIGO: 0,
    NivelDispositivo.PARAGRAFO: 1,
    NivelDispositivo.INCISO: 2,
    NivelDispositivo.ALINEA: 3,
    NivelDispositivo.ITEM: 4,
}
_ASPAS_ABRE = ('"', "“", "”", "'", "‘", "´´", "''")
_FECHA = re.compile(r"[\"”“'’]\s*(?:\(\s*NR\s*\))?\s*[.;,]?\s*$", re.IGNORECASE)
_ANEXO = re.compile(r"ANEXOS?(?:\s+[IVX]+)?")
_FIM = re.compile(r"^(?:Rio de Janeiro|Bras[íi]lia|Petr[óo]polis)\s*,?\s*(?:em\s+)?\d", re.I)
# "Pena - reclusão …", "Pena Detenção …"; não "Pena de tentativa" (epígrafe do CP). No ECA, a
# "Medida Administrativa - …" das infrações administrativas segue a mesma forma.
_PENA = re.compile(
    r"^(?:Penas?|Medida\s+Administrativa)\s*"
    r"(?:[-–—:]|(?=(?i:\s+(?:reclus|deten|multa|pris|pagamento))))"
)
# Alteração sem aspas só quando o dispositivo nomeia a norma alterada (ex.: ECA, art. 263).
_NORMA_NOMEADA = re.compile(r"\b(?:Lei|Decreto|C[óo]digo|Consolida[çc][ãa]o)\b")
_GATILHO = re.compile(
    r"(?:passa(?:m)?\s+a\s+vigorar|com\s+a\s+seguinte\s+reda[çc][ãa]o|seguintes?\s+altera"
    r"|acrescid[oa]s?\s+d[oa]s?\s+seguintes?|acrescente-se|acrescentad[oa]s?\s+d[oa]s?)"
    r"[^:]*:\s*$",
    re.IGNORECASE,
)
_HIERARQUIA = re.compile(
    r"^(?:LIVRO|Livro|PARTE|Parte|T[ÍI]TULO|T[íi]tulo|CAP[ÍI]TULO|Cap[íi]tulo|SE[ÇC][ÃA]O|"
    r"Se[çc][ãa]o|SUBSE[ÇC][ÃA]O|Subse[çc][ãa]o)\b"
)


@dataclass
class _No:
    id: str
    nivel: NivelDispositivo
    pai_id: str | None
    rotulo: str
    textos: list[str]
    anotacoes: list[Anotacao]
    id_fonte: str
    ordem: tuple[int, str]
    removido: bool = False


@dataclass
class _Estado:
    pilha: list[_No] = field(default_factory=list)
    nos: dict[str, _No] = field(default_factory=dict)
    sequencia: list[_No] = field(default_factory=list)
    ultimo: _No | None = None
    depois_de_titulo: bool = False
    bloco: list[str] | None = None
    bloco_dono: _No | None = None
    bloco_inicio: int = 0
    bloco_sem_aspas: list[str] = field(default_factory=list)
    gatilho: "_No | None" = None  # dispositivo que anuncia alteração de outra norma ("…:")
    fim_bloco_sem_aspas: int | None = None  # nº do artigo que encerra o bloco sem aspas
    fora_da_rn303: bool = False  # dentro de dispositivo sem ID na RN-303, até o próximo artigo
    continuacao: "_No | None" = None  # linhas sem rótulo que continuam o texto (SEM_ROTULO)
    tabela: "_No | None" = None  # tabela depois do dispositivo (SEM_ROTULO): fica fora
    apos_pena: bool = False  # a linha anterior foi uma pena: a próxima sem rótulo é epígrafe
    # Pena depois de um inciso, posta no dono da lista: (dono, inciso, texto, anotações). Se vier
    # um irmão do inciso, a lista tem pena por inciso e ela passa para o inciso (CP, art. 197).
    pena_pendente: "tuple[_No, _No, str, list[Anotacao]] | None" = None
    penas_por_item: set[str] = field(default_factory=set)  # pais com pena por inciso


class _Conversor:
    def __init__(
        self, entrada: EntradaCatalogo, revogado: bool, datas_lexml: DatasLexml | None = None
    ) -> None:
        self.entrada = entrada
        self.datas_lexml = datas_lexml
        self.diploma_id = entrada.id
        self.ignorar_risco = revogado  # RN-102: o diploma inteiro está riscado
        self.relatorio = RelatorioIngestao(diploma_id=entrada.id)
        self.e = _Estado()
        self.blocos: list[BlocoAlteracao] = []
        self.fora: Counter[str] = Counter()

    def _erro(self, n: int, motivo: str) -> None:
        self.relatorio.erros.append(f"linha {n}: {motivo}")

    def _texto(self, linha: Linha) -> str:
        texto = linha.completo if self.ignorar_risco else linha.vivo
        for errado, certo in CORRECOES_DE_ROTULO.get(self.diploma_id, {}).items():
            if texto.startswith(errado):
                self.relatorio.rotulos_corrigidos.append(f"{errado!r} → {certo!r}")
                return certo + texto[len(errado) :]
        for errado, certo in CORRECOES_DE_ANOTACAO.get(self.diploma_id, {}).items():
            if errado in texto:
                self.relatorio.anotacoes_corrigidas.append(f"{errado!r} → {certo!r}")
                texto = texto.replace(errado, certo)
        if (m := _ROMANO_COM_L.match(texto)) and romano_para_int(m[1].replace("l", "I")):
            certo = m[1].replace("l", "I")
            self.relatorio.rotulos_corrigidos.append(f"{m[1]!r} → {certo!r}")
            return certo + texto[m.end() :]
        return texto

    def converter(self, linhas: list[Linha]) -> None:
        de = 0
        if self.entrada.planalto_inicio:
            # Ex.: CLT: o decreto-lei que aprova a Consolidação tem os próprios arts. 1º e 2º.
            marca = self.entrada.planalto_inicio
            de = next((i for i, ln in enumerate(linhas) if ln.completo == marca), len(linhas))
        inicio = next(
            (
                i
                for i in range(de, len(linhas))
                if re.match(r"^Art\.?\s*1\s*[º°o.]", linhas[i].completo)
            ),
            None,
        )
        if inicio is None:
            self.relatorio.erros.append("art. 1º não encontrado na página")
            return
        self.fora["antes_do_art1"] = inicio
        for n in range(inicio, len(linhas)):
            linha = linhas[n]
            if _FIM.match(linha.completo) and self.e.bloco is None:
                self.fora["depois_da_assinatura"] = len(linhas) - n
                break
            if _ANEXO.fullmatch(linha.completo) and self.e.bloco is None:
                # Anexo (ex.: quadro de atividades da CLT): tabela fora da base.
                self.fora["anexo_e_depois"] = len(linhas) - n
                break
            self._linha(n, linha)
        if self.e.bloco is not None:
            self._erro(self.e.bloco_inicio, "bloco de alteração sem aspas de fechamento")
        if self.e.fim_bloco_sem_aspas is not None:
            self._erro(self.e.bloco_inicio, "bloco de alteração sem aspas não terminou")

    def _fechar_bloco_sem_aspas(self) -> None:
        e = self.e
        assert e.bloco_dono is not None
        conteudo = limpar(" ".join(ler_anotacoes(t)[0] for t in e.bloco_sem_aspas))
        if not conteudo:
            self._erro(e.bloco_inicio, "bloco de alteração sem texto")
        else:
            self.blocos.append(
                BlocoAlteracao(self.diploma_id, e.bloco_dono.id, f"linha{e.bloco_inicio}", conteudo)
            )
            self.relatorio.em_blocos_de_alteracao.append(f"linha{e.bloco_inicio}")
        e.bloco_dono, e.fim_bloco_sem_aspas, e.bloco_sem_aspas = None, None, []

    def _linha(self, n: int, linha: Linha) -> None:
        texto = self._texto(linha)
        e = self.e
        if e.bloco is not None:
            self._no_bloco(n, texto)
            return
        if not texto:
            self._so_riscado(n, linha)
            return
        if e.fim_bloco_sem_aspas is not None:
            rot0 = ler_rotulo(texto)
            fim = rot0 is not None and rot0.nivel is NivelDispositivo.ARTIGO
            if not (fim and rot0 is not None and rot0.ordem[0] >= e.fim_bloco_sem_aspas):
                assert e.bloco_dono is not None
                e.bloco_sem_aspas.append(texto)
                return
            self._fechar_bloco_sem_aspas()
        if e.gatilho is not None:
            dono, e.gatilho = e.gatilho, None
            rot1 = ler_rotulo(texto)
            if (
                not texto.startswith(_ASPAS_ABRE)
                and (rot1 is None or rot1.nivel is not NivelDispositivo.ARTIGO)
                and _NORMA_NOMEADA.search(" ".join(dono.textos))
            ):
                # Alteração sem aspas (ex.: ECA, art. 263): vai até o próximo artigo do diploma.
                art = dono.id.split(".")[0]
                e.bloco_dono, e.bloco_inicio = dono, n
                e.fim_bloco_sem_aspas = e.nos[art].ordem[0] + 1
                e.bloco_sem_aspas = [texto]
                return
        if m := _SUFIXO_DUPLO.match(texto):
            self.relatorio.rotulos_fora_da_rn303.append(m.group(0).strip())
            e.fora_da_rn303, e.pilha, e.ultimo = True, [], None
            e.continuacao = e.tabela = None
            self.fora["fora_da_rn303"] += 1
            return
        if e.fora_da_rn303:
            rot2 = ler_rotulo(texto)
            if rot2 is None or rot2.nivel is not NivelDispositivo.ARTIGO:
                self.fora["fora_da_rn303"] += 1
                return
            e.fora_da_rn303 = False
        if e.tabela is not None:
            # A tabela vai até o próximo rótulo do nível do dono ou acima ("a) Até …" dentro
            # dela é linha da tabela, não alínea).
            rot3 = ler_rotulo(texto)
            if rot3 is None or _RANK[rot3.nivel] > max(_RANK[e.tabela.nivel], 1):
                self.fora["tabela"] += 1
                return
            e.tabela = None
        if texto.startswith(_ASPAS_ABRE):
            if e.ultimo is None:
                self._erro(n, "bloco de alteração fora de dispositivo")
                return
            e.bloco, e.bloco_dono, e.bloco_inicio = [], e.ultimo, n
            self._no_bloco(n, texto)
            return
        if grupo := _grupo(texto):
            for item in grupo:
                self._dispositivo(n, item)
            return
        rot = ler_rotulo(texto)
        if rot is None:
            self._sem_rotulo(n, texto, linha)
            return
        self._dispositivo(n, rot)

    def _so_riscado(self, n: int, linha: Linha) -> None:
        self.fora["so_riscado"] += 1

    def _sem_rotulo(self, n: int, texto: str, linha: Linha) -> None:
        e = self.e
        # Pena por item só quando o irmão vem logo depois da pena (CP, art. 197); com epígrafe no
        # meio (CP, art. 121, § 2º), a pena é do dono da lista.
        pendente, e.pena_pendente = e.pena_pendente, None
        if (
            not self.ignorar_risco
            and linha.riscado
            and (rot := ler_rotulo(linha.riscado))
            and _REVOGADO.match(texto)
        ):
            # Rótulo e texto antigos riscados, marca de revogação viva: dispositivo revogado.
            self._dispositivo(n, Rotulo(rot.nivel, rot.segmento, rot.ordem, rot.rotulo, texto))
            return
        resto, anotacoes = ler_anotacoes(texto)
        if anotacoes and not resto:
            e.pena_pendente = pendente
            if e.depois_de_titulo or e.ultimo is None:
                self.fora["anotacao_de_titulo"] += 1
                return
            e.ultimo.anotacoes.extend(anotacoes)
            return
        if _PENA.match(texto) and e.ultimo is not None and not e.depois_de_titulo:
            # Depois de uma lista, a pena vale para o artigo ou parágrafo que a contém, não para
            # o último item; se a lista tem pena por item, vale para o item.
            e.apos_pena = True
            item = e.ultimo
            if item.nivel in (NivelDispositivo.ARTIGO, NivelDispositivo.PARAGRAFO) or (
                item.pai_id in e.penas_por_item and "".join(item.textos).endswith(":")
            ):
                item.textos.append(resto)
                item.anotacoes.extend(anotacoes)
                return
            dono = next(
                (
                    x
                    for x in reversed(e.pilha)
                    if x.nivel in (NivelDispositivo.ARTIGO, NivelDispositivo.PARAGRAFO)
                ),
                None,
            )
            if dono is None:
                self._erro(n, "pena sem artigo ou parágrafo")
                return
            if resto in dono.textos:
                # A mesma pena repetida depois de incisos acrescentados (CP, art. 121, § 2º).
                dono.anotacoes.extend(anotacoes)
                return
            dono.textos.append(resto)
            dono.anotacoes.extend(anotacoes)
            e.pena_pendente = (dono, item, resto, anotacoes)
            return
        if grupo := _grupo(texto):
            for rot in grupo:
                self._dispositivo(n, rot)
            return
        if _SUSPEITA.search(resto):
            self._erro(n, f"anotação não reconhecida: {texto[:80]!r}")
            return
        if _CARA_DE_ROTULO.match(texto):
            # Rótulo que o adaptador não lê: pular deixaria um dispositivo fora da base.
            self._erro(n, f"rótulo não reconhecido: {texto[:60]!r}")
            return
        if _HIERARQUIA.match(texto):
            e.depois_de_titulo = True
            self.fora["hierarquia"] += 1
            return
        if e.continuacao is not None and not e.depois_de_titulo:
            if re.search(r"[.;:,]$", resto):
                e.continuacao.textos.append(resto)
                e.continuacao.anotacoes.extend(anotacoes)
                return
            # Só linha de prosa (termina em pontuação) continua o texto; epígrafe solta logo
            # depois de uma continuação (sem palavra de título) fica fora, como epígrafe.
            e.continuacao = None
            self.fora["sem_rotulo"] += 1
            e.depois_de_titulo = True
            return
        if e.ultimo and not e.depois_de_titulo and not e.apos_pena:
            # Linha sem rótulo logo depois de um dispositivo: continuação do texto, tabela,
            # epígrafe ou nota. Só a tabela fechada `SEM_ROTULO` decide. Depois de "…:", fora
            # dela, vira erro, para não truncar o texto; depois de ponto, é epígrafe.
            tratamento = SEM_ROTULO.get(self.diploma_id, {}).get(e.ultimo.id)
            if tratamento in _FORA_CONFERIDO:
                self.fora[_FORA_CONFERIDO[tratamento]] += 1
                e.depois_de_titulo = True  # o que vier depois, até o próximo rótulo, fica fora
                return
            if tratamento == "continuacao":
                e.continuacao = e.ultimo
                e.ultimo.textos.append(resto)
                e.ultimo.anotacoes.extend(anotacoes)
                return
            if tratamento == "tabela":
                e.tabela = e.ultimo
                self.relatorio.tabelas_fora.append(e.ultimo.id)
                self.fora["tabela"] += 1
                return
            dois_pontos = "".join(e.ultimo.textos).endswith(":")
            if dois_pontos and tratamento != "epigrafe":
                self._erro(n, f"linha sem rótulo depois de {e.ultimo.id} (termina em ':')")
                e.depois_de_titulo = True
                return
            if dois_pontos:
                self.fora["epigrafe_apos_dois_pontos"] += 1
        # Epígrafe, nome de título: não é dispositivo, e a anotação solta que vier depois vale
        # para ela.
        self.fora["sem_rotulo"] += 1
        e.depois_de_titulo = True

    def _no_bloco(self, n: int, texto: str) -> None:
        e = self.e
        assert e.bloco is not None and e.bloco_dono is not None
        sem, _ = ler_anotacoes(texto)
        if sem:
            e.bloco.append(sem)
        if _FECHA.search(sem or texto):
            conteudo = limpar(" ".join(e.bloco)).strip("\"“”'‘’ ")
            conteudo = re.sub(r"\(\s*NR\s*\)\s*$", "", conteudo).strip("\"“”'‘’ .")
            dono = e.bloco_dono
            if conteudo:
                self.blocos.append(
                    BlocoAlteracao(self.diploma_id, dono.id, f"linha{e.bloco_inicio}", conteudo)
                )
                self.relatorio.em_blocos_de_alteracao.append(f"linha{e.bloco_inicio}")
            e.bloco, e.bloco_dono = None, None

    def _dispositivo(self, n: int, rot: Rotulo) -> None:
        e = self.e
        if rot.nivel is NivelDispositivo.ARTIGO:
            pai = None
            e.pilha = []
        else:
            permitidos = _PAIS[rot.nivel]
            while e.pilha and e.pilha[-1].nivel not in permitidos:
                e.pilha.pop()
            if (
                rot.nivel is NivelDispositivo.ALINEA
                and rot.ordem[0] > ord("a")
                and e.pilha
                and not self._continuar_alineas(n, rot)
            ):
                return
            if not e.pilha:
                if rot.nivel is NivelDispositivo.ITEM:
                    self.fora["sem_rotulo"] += 1  # numeração solta (ex.: tabela)
                    return
                self._erro(n, f"{rot.rotulo!r} sem dispositivo pai")
                return
            pai = e.pilha[-1]
        pai_id = pai.id if pai else None
        id_canonico = f"{pai_id}.{rot.segmento}" if pai_id else f"{self.diploma_id}:{rot.segmento}"

        irmaos = [
            x for x in e.sequencia if x.pai_id == pai_id and x.nivel is rot.nivel and not x.removido
        ]
        anterior = irmaos[-1] if irmaos else None
        # Só o número conta: "§ 1º-A" pode vir antes ou depois do "§ 1º".
        if anterior is not None and rot.ordem[0] < anterior.ordem[0] and id_canonico not in e.nos:
            self._erro(n, f"{id_canonico} fora de ordem (depois de {anterior.id})")
            return
        if id_canonico in e.nos and not e.nos[id_canonico].removido:
            antigo = e.nos[id_canonico]
            if not self.ignorar_risco:
                # Diploma vigente: a redação antiga vem riscada e é ignorada; um rótulo vivo
                # repetido é defeito de leitura (ex.: sufixo não lido), nunca substituição.
                self._erro(n, f"{id_canonico} repetido")
                return
            if (
                anterior is not None
                and antigo is not anterior
                and not self._ancestral(antigo, anterior)
            ):
                if not self.ignorar_risco or rot.nivel is NivelDispositivo.ARTIGO:
                    self._erro(n, f"{id_canonico} repetido fora de sequência")
                    return
                # RN-102 (tudo riscado): a lista recomeça; a versão anterior sai inteira, do
                # rótulo repetido em diante.
                for x in irmaos[irmaos.index(antigo) + 1 :]:
                    self._remover(x)
            self._remover(antigo)
            self.relatorio.rotulos_repetidos.append(id_canonico)

        renumerado, mesmo_texto = self._paragrafo_unico_renumerado(rot, anterior, pai_id)
        if renumerado is not None:
            # RN-106: o "Parágrafo único" logo antes do "§ 1º" do mesmo dono é a posição
            # anterior do parágrafo renumerado (a página nem sempre a risca, ex.: CLT, art. 634).
            # Fica só a posição nova; com o mesmo texto, ela leva o histórico da anterior
            # (decisão de 04/12/2026). Com outro texto, a página não diz de onde veio o § 1º
            # (CPC/1973, art. 518), e valem só as anotações dele.
            self._remover(renumerado)
            self.relatorio.paragrafos_unicos_renumerados.append(renumerado.id)

        resto, anotacoes = ler_anotacoes(rot.resto)
        no = _No(
            id=id_canonico,
            nivel=rot.nivel,
            pai_id=pai_id,
            rotulo=rot.rotulo,
            textos=[resto] if resto else [],
            anotacoes=anotacoes,
            id_fonte=f"linha{n}",
            ordem=rot.ordem,
        )
        if renumerado is not None and mesmo_texto:
            no.anotacoes[:0] = renumerado.anotacoes
        e.nos[id_canonico] = no
        e.sequencia.append(no)
        e.pilha.append(no)
        if e.pena_pendente is not None:
            dono, item, texto_pena, anot = e.pena_pendente
            # Pena por item: o irmão vem logo depois da pena, e o item termina em ":" (anuncia a
            # própria pena). Sem o ":", é inciso acrescentado depois da pena do dono.
            if (
                no.pai_id == item.pai_id
                and no.nivel is item.nivel
                and "".join(item.textos).endswith(":")
            ):
                dono.textos.remove(texto_pena)
                for a in anot:
                    dono.anotacoes.remove(a)
                item.textos.append(texto_pena)
                item.anotacoes.extend(anot)
                if item.pai_id is not None:
                    e.penas_por_item.add(item.pai_id)
            e.pena_pendente = None
        e.ultimo = no
        e.apos_pena = False
        e.continuacao = None
        e.depois_de_titulo = False
        e.gatilho = no if _GATILHO.search(resto) else None

    def _continuar_alineas(self, n: int, rot: Rotulo) -> bool:
        """ "a) …: I - …; II - …; b) …" (CLT, art. 652): a alínea b volta ao dono da alínea a,
        mas só quando entre as duas há apenas incisos desse mesmo dono. Fora disso, o salto
        mudaria o pai em silêncio: vira erro (devolve False)."""
        e = self.e
        anterior = chr(rot.ordem[0] - 1)
        while anterior in "kwy":  # o alfabeto da época não tinha k, w e y
            anterior = chr(ord(anterior) - 1)
        if f"{e.pilha[-1].id}.ali{anterior}" in e.nos:
            return True  # caso comum: o pai natural já tem a alínea anterior
        for i in range(len(e.pilha) - 2, -1, -1):
            dono = e.pilha[i]
            irma = e.nos.get(f"{dono.id}.ali{anterior}")
            if irma is None or irma.removido:
                continue
            depois = [x for x in e.sequencia[e.sequencia.index(irma) + 1 :] if not x.removido]
            if all(x.nivel is NivelDispositivo.INCISO and x.pai_id == dono.id for x in depois):
                e.pilha = e.pilha[: i + 1]
                # RN-105 v1.7: os incisos eram da alínea; ficam no dono e vão para a lista,
                # com a posição na fonte.
                for x in depois:
                    na_fonte = f"{irma.id}.{x.id.rpartition('.')[2]}"
                    self.relatorio.estrutura_fora_do_padrao[x.id] = na_fonte
                return True
            self._erro(n, f"alínea {rot.rotulo!r} sem a anterior no pai atual ({e.pilha[-1].id})")
            return False
        return True

    def _ancestral(self, antigo: _No, outro: _No) -> bool:
        return outro.id.startswith(antigo.id + ".")

    def _paragrafo_unico_renumerado(
        self, rot: Rotulo, anterior: "_No | None", pai_id: str | None
    ) -> "tuple[_No | None, bool]":
        """RN-106 (decisão do usuário de 04/12/2026): o parágrafo único vigente lido logo antes
        do § 1º do mesmo dono é a posição anterior do § 1º, quando o § 1º não é vetado nem
        revogado (CTN, art. 205: a renumeração caiu com o veto). Nos diplomas vigentes, exige
        também a prova na página: anotação "Renumerado" no § 1º ou o mesmo texto. Devolve o
        parágrafo único (ou None) e se o texto é o mesmo (só espaço ou ponto final repetido)."""
        nada: tuple[_No | None, bool] = (None, False)
        if (
            rot.segmento != "par1"
            or anterior is None
            or anterior.id != f"{pai_id}.parunico"
            or self.e.ultimo is not anterior
        ):
            return nada
        texto_novo, anot_novas = ler_anotacoes(rot.resto)
        texto_novo, texto_antigo = limpar(texto_novo), limpar(" ".join(anterior.textos))
        for texto in (texto_novo, texto_antigo):
            if not texto or _VETADO.match(texto) or _REVOGADO.match(texto):
                return nada
        if any(_tipo(a) == "revogacao" for a in anterior.anotacoes):
            return nada
        mesmo = re.sub(r"\.+$", ".", texto_novo) == re.sub(r"\.+$", ".", texto_antigo)
        if not self.ignorar_risco and not (
            mesmo or any(re.match(r"Renumerad", a.verbo, re.I) for a in anot_novas)
        ):
            return nada
        return anterior, mesmo

    def _remover(self, no: _No) -> None:
        for x in self.e.sequencia:
            if x is no or x.id.startswith(no.id + "."):
                x.removido = True
        self.e.pilha = [x for x in self.e.pilha if not x.removido]

    # --- Fechamento ---------------------------------------------------------------------------

    def dispositivos(self) -> list[Dispositivo]:
        saida: list[Dispositivo] = []
        for no in self.e.sequencia:
            if no.removido:
                continue
            try:
                saida.append(self._montar(no, len(saida) + 1))
            except _Recusa as r:
                self.relatorio.erros.append(f"{no.id_fonte} ({no.id}): {r}")
        return saida

    def _montar(self, no: _No, ordem: int) -> Dispositivo:
        texto = limpar(" ".join(no.textos))
        if re.fullmatch(r"[\s.;,:]*", texto):
            texto = ""  # "Art. 43. (Revogado pela …)." deixa só o ponto
        revogacoes = [a for a in no.anotacoes if _tipo(a) == "revogacao"]
        alteracoes = [a for a in no.anotacoes if _tipo(a) == "alteracao"]
        if _VETADO.match(texto):
            status = StatusDispositivo.VETADO
        elif _REVOGADO.match(texto) or revogacoes:
            status = StatusDispositivo.REVOGADO
        else:
            status = StatusDispositivo.VIGENTE
        if any(_tipo(a) == "retificacao" for a in no.anotacoes):
            raise _Recusa("redação corrigida por retificação do próprio diploma (RN-107)")
        restauracoes = [a for a in no.anotacoes if _tipo(a) == "restauracao"]
        restaurada: tuple[str, date] | _Original | None = None
        if status is StatusDispositivo.VIGENTE and restauracoes:
            restaurada = self._restauracao(no.id, restauracoes, alteracoes)
        if not texto and status is StatusDispositivo.VIGENTE:
            # A página só traz o rótulo (ex.: "§ 1º (Vide ADIN …)"): o dispositivo existe, mas a
            # fonte não tem o texto. Decisão judicial não muda texto nem status (RN-106).
            self.relatorio.vigentes_sem_texto.append(no.id)
        revogado_por = _norma_com_data(revogacoes[-1]) if revogacoes else None
        if revogado_por is None and status is StatusDispositivo.REVOGADO:
            m = re.search(r"\bpel[oa]s?\s+(.+?)\)?$", texto, re.IGNORECASE)
            revogado_por = m.group(1).strip() if m else None
        if revogado_por is None and status is StatusDispositivo.REVOGADO and alteracoes:
            # "I - (revogado); (Redação dada pela Lei …)": a norma que deu a redação "(revogado)".
            revogado_por = _norma_com_data(self._mais_recente(alteracoes))
        alterado_por, data_alt = None, None
        if isinstance(restaurada, _Original):
            self.relatorio.redacao_original_restaurada += 1
        elif restaurada is not None:
            alterado_por, data_alt = restaurada
        elif status is StatusDispositivo.VIGENTE and alteracoes:
            escolhida = self._mais_recente(alteracoes)
            alterado_por, data_alt = _norma_com_data(escolhida), escolhida.data
            if data_alt is None:
                data_alt = self._data_pelo_lexml(alterado_por)
            if data_alt is None:
                self.relatorio.sem_data_alteracao.append(no.id)
        return Dispositivo(
            id=no.id,
            diploma_id=self.diploma_id,
            pai_id=no.pai_id,
            ordem=ordem,
            rotulo=no.rotulo,
            texto=texto or _MARCA_VAZIA.get(status, ""),
            status=status,
            revogado_por=revogado_por,
            alterado_por=alterado_por,
            data_ultima_alteracao=data_alt,
            nivel=no.nivel,
            id_fonte=no.id_fonte,
            anotacoes=tuple(dict.fromkeys(a.texto for a in no.anotacoes)),
        )

    def _data_pelo_lexml(self, norma: str) -> date | None:
        """RN-107: sem a data completa na fonte, ela é buscada nos metadados do LexML. Vale só
        com tipo, número e ano conferidos no título (ver `ipsis.base.lexml.data_no_titulo`)."""
        chave = norma_para_lexml(norma)
        if self.datas_lexml is None or chave is None:
            return None
        data = self.datas_lexml(*chave)
        if data is None or data.year != chave[2]:
            return None
        self.relatorio.datas_pelo_lexml[norma] = data.isoformat()
        return data

    def _restauracao(
        self, id_: str, restauracoes: list[Anotacao], alteracoes: list[Anotacao]
    ) -> "tuple[str, date] | _Original | None":
        """RN-107 com a tabela fechada `RESTAURACOES`: a redação restaurada é a anterior à norma
        suspensa. Uma alteração posterior à restauração continua valendo (devolve None, e o
        caminho comum escolhe a mais recente)."""
        regras = RESTAURACOES.get(self.diploma_id, ())
        anos: list[int] = []
        resultado: tuple[str, date] | _Original | None = None
        for a in restauracoes:
            regra = next((r for r in regras if r.anotacao.search(a.texto)), None)
            if regra is None:
                raise _Recusa(
                    "redação restabelecida sem regra em RESTAURACOES: a página não diz que norma "
                    "deu a redação restaurada (RN-107)"
                )
            anos.append(regra.ano)
            resultado = next(
                (
                    (norma, data)
                    for prefixo, (norma, data) in regra.redacao_anterior.items()
                    if id_ == prefixo or id_.startswith(prefixo + ".")
                ),
                _ORIGINAL,
            )
        if alteracoes:
            if any(a.ano is None or a.ano <= max(anos) for a in alteracoes):
                raise _Recusa("alteração e restauração sem ordem certa entre elas (RN-107)")
            return None
        return resultado

    @staticmethod
    def _mais_recente(alteracoes: list[Anotacao]) -> Anotacao:
        """RN-107: vale a mais recente; empate de ano sem data completa não se resolve."""
        normas = {_norma_com_data(a): a for a in alteracoes}
        if len(normas) == 1:
            return next(iter(normas.values()))
        if any(a.ano is None for a in normas.values()):
            raise _Recusa("alteração sem ano: não dá para saber a mais recente (RN-107)")
        maior = max(a.ano or 0 for a in normas.values())
        do_ano = [a for a in normas.values() if a.ano == maior]
        if len(do_ano) == 1:
            return do_ano[0]
        if any(a.data is None for a in do_ano):
            raise _Recusa("alterações do mesmo ano sem data completa (RN-107)")
        return max(do_ano, key=lambda a: a.data or date.min)


class _Original:
    """Marca: a redação restaurada é a original do diploma (RN-107: campos vazios)."""


_ORIGINAL = _Original()


@dataclass(frozen=True, slots=True)
class Restauracao:
    """Anotação "Redação restabelecida pela norma X": X suspendeu uma norma Y e restaurou a
    redação anterior a Y. `redacao_anterior` lista os dispositivos (prefixo do ID, que cobre os
    filhos) cuja redação anterior a Y veio de outra norma; fora dela, é a original."""

    anotacao: re.Pattern[str]
    ano: int
    redacao_anterior: dict[str, tuple[str, date]]


# Regra fechada e versionada, decidida pelo usuário em 03/12/2026 (RN-107 sem mudança).
# CLT, "Redação restabelecida pelo Decreto-lei nº 8.987-A, de 1946": o DL 8.987-A suspendeu a
# execução do DL 8.740, de 19/01/1946 (que alterou os arts. 511, 513 e 514 e revogou o 512) e
# restabeleceu o que ele alterou ou revogou. A redação anterior ao DL 8.740 é a do DL 5.452/1943,
# salvo nos dispositivos do Título V alterados pelo DL 8.080, de 11/10/1945: art. 529, alínea a;
# art. 530, parágrafo único; art. 531, § 3º; art. 532 (e §§); art. 555, alínea c.
# Fontes: Planalto, Del8740.htm (cabeçalho "Vigência suspensa pelo Decreto-Lei nº 8.987-A, de
# 1946" e arts. 1º e 2º); publicações originais do DL 8.740 e do DL 8.080 no site da Câmara;
# ficha do DL 8.740 no Senado. A data do DL 8.987-A diverge entre fontes (07/02 ou 15/02/1946),
# o que não importa aqui: na redação original, os campos ficam vazios.
_DL_8080 = ("Decreto-lei nº 8.080, de 11.10.1945", date(1945, 10, 11))
RESTAURACOES: dict[str, tuple[Restauracao, ...]] = {
    "CLT": (
        Restauracao(
            anotacao=re.compile(r"Decreto-?\s*lei\s+n[º°o.]*\s*8\.987-A\b", re.IGNORECASE),
            ano=1946,
            redacao_anterior={
                "CLT:art529.alia": _DL_8080,
                "CLT:art530.parunico": _DL_8080,
                "CLT:art531.par3": _DL_8080,
                "CLT:art532": _DL_8080,
                "CLT:art555.alic": _DL_8080,
            },
        ),
    ),
}


# Erros de digitação no rótulo da página, conferidos pela sequência dos vizinhos. Só o rótulo é
# corrigido; o texto do dispositivo fica como na fonte. Cada uso vai para o relatório.
# O "l" no lugar do "I" ("Il -", "VlIl -") é corrigido pela regra geral `_ROMANO_COM_L`.
CORRECOES_DE_ROTULO: dict[str, dict[str, str]] = {
    "CC_1916": {
        "Art. 1. 400.": "Art. 1.400.",
        "Art. 1.1504.": "Art. 1.504.",
        "Paragrapho unico.": "Parágrafo único.",
        "Parágrafo .único.": "Parágrafo único.",
        "IV Os donos": "IV - Os donos",
        "V os que gratuitamente": "V - os que gratuitamente",
        "1º Não o sendo": "§ 1º Não o sendo",
    },
    "CPC_1973": {"I I - ": "II - ", "I II - ": "III - "},
    "CP": {"III perda": "III - perda"},
    "CLT": {"a. em zona urbana": "a) em zona urbana", "b. em zona rural": "b) em zona rural"},
}

# Ano digitado errado na anotação da página, conferido no link da própria página e no LexML
# (RN-107). Só a anotação é corrigida; o texto do dispositivo fica como na fonte.
CORRECOES_DE_ANOTACAO: dict[str, dict[str, str]] = {
    # Link para .../2009/Lei/L11965.htm; LexML: urn:lex:br:federal:lei:2009;11965.
    "CPC_1973": {"Lei nº 11.965, de 20090)": "Lei nº 11.965, de 2009)"},
}

# Linhas sem rótulo logo depois de um dispositivo, conferidas uma a uma na página (revisões de
# 03/12/2026). "continuacao": as linhas seguintes, até o próximo rótulo, são texto do dispositivo
# (no CC/1916 e no CPC/1973, parágrafos do caput ou do parágrafo sem rótulo próprio); "tabela": a
# tabela fica fora (o dispositivo vai a `tabelas_fora`); "epigrafe": a linha é a epígrafe do
# dispositivo seguinte; "retificacao": nota de errata da página ("Diga-se … em vez de …"), fora
# do texto; "sem_dono": texto entre incisos sem dono certo (inciso anterior ou dono da lista),
# fora da base. Fora desta tabela, a linha depois de "…:" vira erro, e a depois de ponto é
# epígrafe.
SEM_ROTULO: dict[str, dict[str, str]] = {
    "CP": {
        i: "epigrafe"
        for i in (
            "CP:art14",
            "CP:art18",
            "CP:art121.par2.inc8",
            "CP:art128",
            "CP:art161.par1",
            "CP:art169.parunico",
            "CP:art171.par2",
            "CP:art226.inc4",
        )
    },
    "CPP": {"CPP:art472": "continuacao", "CPP:art483.par2": "continuacao"},
    "CLT": {"CLT:art580.inc3": "tabela", "CLT:art674": "continuacao"},
    "CTN": {"CTN:art90": "tabela", "CTN:art91.par1.alia": "tabela", "CTN:art91.par2": "tabela"},
    "CC_1916": {
        **{
            f"CC_1916:{i}": "continuacao"
            for i in (
                "art20.par1",
                "art120",
                "art148",
                "art161",
                "art178.par8",
                "art194",
                "art195",
                "art233",
                "art306",
                "art412",
                "art416",
                "art683",
                "art736",
                "art737",
                "art811",
                "art815.par1",
                "art816.par3",
                "art818",
                "art825",
                "art848",
                "art865",
                "art887",
                "art927",
                "art960",
                "art964",
                "art991",
                "art994",
                "art1057",
                "art1092",
                "art1230",
                "art1262",
                "art1286",
                "art1288",
                "art1307",
                "art1407",
                "art1466",
                "art1468",
                "art1487",
                "art1510",
                "art1514",
                "art1586",
                "art1686",
                "art1720",
                "art1732",
                "art1779",
            )
        },
        "CC_1916:art10": "retificacao",
        "CC_1916:art137": "retificacao",
        "CC_1916:art642": "retificacao",
        "CC_1916:art178.par10.inc6": "sem_dono",
        "CC_1916:art1081.inc1": "sem_dono",
    },
    "CPC_1973": {
        i: "continuacao"
        for i in ("CPC_1973:art13", "CPC_1973:art99.parunico", "CPC_1973:art690.par1")
    },
}
_FORA_CONFERIDO = {"retificacao": "nota_de_retificacao", "sem_dono": "continuacao_sem_dono"}

_MARCA_VAZIA = {StatusDispositivo.VETADO: "(VETADO)", StatusDispositivo.REVOGADO: "(Revogado)"}


class _Recusa(Exception):
    pass


_NUM_GRUPO = r"(\d{1,3}(?:\.\d{3})*)\s*(?:[º°o]\b|[º°])?(?:-([A-Z]{1,2})\b)?"
_GRUPO = re.compile(
    r"^(Arts?\.|§§)\s*((?:" + _NUM_GRUPO + r"\s*(?:,|e|a|ao|até)?\s*)+)(?=\s*(?:[(\-–—.:]|$))"
)


def _grupo(texto: str) -> list[Rotulo]:
    """Rótulo coletivo ("§§ 4º e 5º (Revogados …)", "Arts. 10 a 12. (Revogados …)").

    Só vale para dispositivos sem texto próprio (revogados ou vetados): cada um recebe o resto.
    """
    # "Art. 556. a Art. 560 (Revogado …)", "Art. 561. e Art. 562. (Revogado …)"
    texto = re.sub(
        r"^Art\.?\s*(\d[\d.]*?)[º°o]?\.?\s*(a|e)\s+Art\.?\s*(\d[\d.]*?)[º°o]?\.?(?=\s|\()",
        r"Arts. \1 \2 \3",
        texto,
    )
    m = _GRUPO.match(texto)
    if not m or not re.search(r"\d\D+\d", m.group(2)):
        return []
    resto = texto[m.end() :].lstrip(" .:-–—")
    sem, anotacoes = ler_anotacoes(resto.lstrip(" .:-–—"))
    marcado = _REVOGADO.match(sem) or _VETADO.match(sem)
    if not (marcado or (not sem and any(_tipo(a) == "revogacao" for a in anotacoes))):
        return []
    nivel = NivelDispositivo.ARTIGO if m.group(1).startswith("Art") else NivelDispositivo.PARAGRAFO
    pref = "art" if nivel is NivelDispositivo.ARTIGO else "par"
    itens = [
        (int(x.group(1).replace(".", "")), (x.group(2) or ""))
        for x in re.finditer(_NUM_GRUPO, m.group(2))
    ]
    faixa = re.search(r"\d\D*\b(?:a|ao|até)\b", m.group(2))
    if faixa and len(itens) == 2 and not itens[0][1] and not itens[1][1]:
        itens = [(i, "") for i in range(itens[0][0], itens[1][0] + 1)]
    elif faixa:
        return []
    rotulo = texto[: m.end()].strip()
    return [Rotulo(nivel, f"{pref}{i}{suf}", (i, suf), rotulo, resto) for i, suf in itens]


_SEG_FILHO = re.compile(r"\.(par|inc|ali|item)(\d+|[a-z]|unico)$")


def _lacunas(dispositivos: list[Dispositivo]) -> list[str]:
    """Irmãos sem sufixo que faltam na sequência (§ 1º, § 3º sem o 2º; a), c) sem o b)).
    Buraco assim é dispositivo perdido pela leitura ou ausente da fonte (RN-105)."""
    grupos: dict[tuple[str, str], set[int]] = {}
    for d in dispositivos:
        m = _SEG_FILHO.search(d.id)
        if m is None or d.pai_id is None:
            continue
        if m[2] == "unico":
            grupos.setdefault((d.pai_id, "par"), set()).add(1)  # "Parágrafo único" e "§ 2º"
            continue
        v = m[2]
        grupos.setdefault((d.pai_id, m[1]), set()).add(ord(v) - 96 if v.isalpha() else int(v))
    saida: list[str] = []
    for (pai, seg), ns in grupos.items():
        for i in range(1, max(ns)):
            # O alfabeto da época não tinha k, w e y: as alíneas pulam essas letras.
            if i not in ns and not (seg == "ali" and chr(i + 96) in "kwy"):
                saida.append(f"{pai}.{seg}{chr(i + 96) if seg == 'ali' else i}")
    return saida


def converter_planalto(
    conteudo: bytes,
    entrada: EntradaCatalogo,
    metadados: MetadadosFonte,
    datas_lexml: DatasLexml | None = None,
) -> ResultadoConversao:
    """Converte a página compilada do Planalto em dispositivos da base. `datas_lexml` completa a
    data da norma alteradora quando a fonte só traz o ano (RN-107)."""
    linhas = linhas_da_pagina(decodificar(conteudo))
    conferir_epigrafe(linhas, entrada)
    conv = _Conversor(entrada, revogado=entrada.revogado, datas_lexml=datas_lexml)
    conv.converter(linhas)
    dispositivos = conv.dispositivos()
    r = conv.relatorio
    r.total_dispositivos = len(dispositivos)
    r.por_nivel = dict(sorted(Counter(d.nivel.value for d in dispositivos).items()))
    r.por_status = dict(sorted(Counter(d.status.value for d in dispositivos).items()))
    vigentes = [d.id for d in dispositivos if d.status is StatusDispositivo.VIGENTE]
    r.revogados_com_filhos_vigentes = [
        d.id
        for d in dispositivos
        if d.status is not StatusDispositivo.VIGENTE
        and any(i.startswith(d.id + ".") for i in vigentes)
    ]
    r.linhas_fora_de_dispositivo = dict(sorted(conv.fora.items()))
    numeros = {
        int(m.group(1))
        for d in dispositivos
        if d.nivel is NivelDispositivo.ARTIGO and (m := re.search(r":art(\d+)", d.id))
    }
    # Artigo que a página simplesmente não traz (nem como revogado): fica fora da base.
    r.artigos_ausentes = [i for i in range(1, max(numeros, default=0)) if i not in numeros]
    r.lacunas_de_sequencia = _lacunas(dispositivos)
    ids = {d.id for d in dispositivos}
    r.estrutura_fora_do_padrao = {
        i: fonte for i, fonte in r.estrutura_fora_do_padrao.items() if i in ids
    }
    return ResultadoConversao(metadados, dispositivos, r, conv.blocos)
