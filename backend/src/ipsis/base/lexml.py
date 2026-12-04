"""Consulta ao LexML: T1 e FORA_DA_BASE do gerador (RN-803) e do validador (RN-402, passo 1).

Usa o resolvedor de URN (`/urn/urn:lex:br:federal:lei:{ano};{numero}`): a busca SRU do LexML
cai na verificação anti-robô a partir da nuvem, mas o resolvedor responde (achado de 01/12/2026).
As respostas ficam guardadas para que o conjunto seja regenerado sem rede (RN-806).
"""

import json
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol

import httpx

from ipsis.clock import today_in_brazil
from ipsis.domain import TipoDiploma
from ipsis.official_sources import require_official_source

URL_RESOLVER = "https://www.lexml.gov.br/urn/"
_TITULO = re.compile(r"<title>\s*([^<]*)", re.IGNORECASE)
NAO_ENCONTRADA = "urn não encontrada"


@dataclass(frozen=True, slots=True)
class RespostaLexml:
    """Resultado de uma consulta: `existe` é None quando a resposta não é conclusiva."""

    urn: str
    existe: bool | None
    titulo: str
    consultado_em: date

    def como_evidencia(self) -> dict[str, Any]:
        return {
            "fonte": "LexML (resolvedor de URN)",
            "urn": self.urn,
            "url": URL_RESOLVER + self.urn,
            "existe": self.existe,
            "titulo": self.titulo,
            "consultado_em": self.consultado_em.isoformat(),
        }


class ConsultaLexml(Protocol):
    def consultar_lei(self, numero: int, ano: int) -> RespostaLexml: ...


def urn_lei(numero: int, ano: int) -> str:
    return f"urn:lex:br:federal:lei:{ano};{numero}"


def interpretar(urn: str, numero: int, ano: int, html: str, hoje: date) -> RespostaLexml:
    """Lê o título da página do resolvedor. Só "urn não encontrada" prova a inexistência;
    a existência exige número e ano no título."""
    m = _TITULO.search(html)
    titulo = " ".join(m[1].split()) if m else ""
    milhar = f"{numero:,}".replace(",", ".")
    existe: bool | None
    if NAO_ENCONTRADA in titulo.casefold():
        existe = False
    elif re.match(rf"Lei n[ºo°] {re.escape(milhar)}\b", titulo) and re.search(
        rf"\b{ano}\b", titulo
    ):
        existe = True
    else:
        existe = None
    return RespostaLexml(urn, existe, titulo[:200], hoje)


class ResolverLexml:
    """Consulta real, pela rede."""

    def __init__(
        self,
        cliente: httpx.Client | None = None,
        *,
        esperas: tuple[float, ...] = (5.0, 20.0, 60.0),
        pausa: float = 0.0,
    ) -> None:
        self._cliente = cliente or httpx.Client(timeout=60.0, follow_redirects=True)
        self._esperas = esperas  # novas tentativas depois de 5xx, 429 ou falha de conexão
        self._pausa = pausa  # entre consultas, para não sobrecarregar o resolvedor

    def titulo(self, urn: str) -> str | None:
        """Título da página do resolvedor, ou None se ele não respondeu depois das tentativas.
        A página da verificação anti-robô também conta como falta de resposta."""
        url = URL_RESOLVER + urn
        require_official_source(url)
        for espera in (*self._esperas, None):
            time.sleep(self._pausa)
            try:
                resposta = self._cliente.get(url)
            except httpx.TransportError:
                resposta = None
            if resposta is not None and resposta.status_code < 500 and resposta.status_code != 429:
                if resposta.status_code != 200:
                    return None
                m = _TITULO.search(resposta.text)
                titulo = " ".join(m[1].split()) if m else ""
                return None if _ANTI_ROBO in titulo.casefold() else titulo
            if espera is None:
                return None
            time.sleep(espera)
        return None

    def consultar_lei(self, numero: int, ano: int) -> RespostaLexml:
        urn = urn_lei(numero, ano)
        url = URL_RESOLVER + urn
        require_official_source(url)
        resposta = self._cliente.get(url)
        resposta.raise_for_status()
        return interpretar(urn, numero, ano, resposta.text, today_in_brazil())


class SemConsulta(RuntimeError):
    """Consulta ausente do arquivo guardado, com a rede desligada."""


class ConsultaGuardada:
    """Respostas guardadas em JSON; consulta a rede (se houver) só para o que falta."""

    def __init__(self, caminho: Path, rede: ConsultaLexml | None = None) -> None:
        self._caminho = caminho
        self._rede = rede
        self._dados: dict[str, dict[str, Any]] = (
            json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}
        )
        self.novas = 0

    def consultar_lei(self, numero: int, ano: int) -> RespostaLexml:
        urn = urn_lei(numero, ano)
        if urn not in self._dados:
            if self._rede is None:
                raise SemConsulta(urn)
            r = self._rede.consultar_lei(numero, ano)
            self._dados[urn] = {
                "existe": r.existe,
                "titulo": r.titulo,
                "consultado_em": r.consultado_em.isoformat(),
            }
            self.novas += 1
        d = self._dados[urn]
        return RespostaLexml(urn, d["existe"], d["titulo"], date.fromisoformat(d["consultado_em"]))

    def gravar(self, usadas: set[str] | None = None) -> None:
        """Grava as respostas (só as usadas, se informado), em ordem estável."""
        dados = {k: v for k, v in self._dados.items() if usadas is None or k in usadas}
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        self._caminho.write_text(
            json.dumps(dict(sorted(dados.items())), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


# --- RN-107: data da norma alteradora ---------------------------------------------------------

_ANTI_ROBO = "verificação de segurança"
_NOMES_URN = {
    "lei": r"Lei",
    "lei.complementar": r"Lei\s+Complementar",
    "decreto.lei": r"Decreto[-\s]?Lei",
    "medida.provisoria": r"Medida\s+Provis[óo]ria",
}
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
_DATA_TITULO = re.compile(
    r"\s*,?\s+de\s+(?:(\d{1,2})[º°o]?\s+de\s+([^\W\d_]+)\s+de\s+(\d{4})|(\d{2})/(\d{2})/(\d{4}))\b"
)


def urn_norma(tipo_urn: str, numero: str, ano: int) -> str:
    """URN só com o ano (o resolvedor aceita), ex.: urn:lex:br:federal:lei:2020;3333."""
    return f"urn:lex:br:federal:{tipo_urn}:{ano};{numero}"


def data_no_titulo(titulo: str, tipo_urn: str, numero: str, ano: int) -> date | None:
    """RN-107: a data da norma, lida do título do resolvedor. Só vale se o título começar pelo
    mesmo tipo e número e a data for do mesmo ano; fora disso, None."""
    nome = _NOMES_URN.get(tipo_urn)
    base, _, reedicao = numero.partition("-")
    if nome is None or not base.isdigit():
        return None
    milhar = f"{int(base):,}".replace(",", ".")
    num = rf"(?:{re.escape(milhar)}|{base})" + (rf"-{re.escape(reedicao)}" if reedicao else "")
    m = re.match(rf"{nome}\s+n[ºo°]\.?\s*{num}(?![\d-]|\.\d)", titulo, re.IGNORECASE)
    if m is None:
        return None
    d = _DATA_TITULO.match(titulo, m.end())
    if d is None:
        return None
    try:
        if d[1]:
            mes = _MESES.get(d[2].casefold())
            data = date(int(d[3]), mes, int(d[1])) if mes else None
        else:
            data = date(int(d[6]), int(d[5]), int(d[4]))
    except ValueError:
        return None
    return data if data is not None and data.year == ano else None


class DatasGuardadas:
    """RN-107: data da norma alteradora pelo LexML, com as respostas guardadas em JSON
    versionado, para a base sair igual sem rede. Sem rede ou sem resposta, devolve None, e o
    adaptador conta o caso. Só se guarda a resposta que confirma a data: "urn não encontrada" ou
    outra página inconclusiva é consultada de novo na próxima ingestão com rede (ex.: lei ainda
    não indexada), e sem rede dá o mesmo None."""

    def __init__(self, caminho: Path, rede: ResolverLexml | None) -> None:
        self._caminho = caminho
        self._rede = rede
        self.respostas: dict[str, dict[str, str]] = (
            json.loads(caminho.read_text(encoding="utf-8")) if caminho.exists() else {}
        )
        self._sem_resposta: set[str] = set()
        self.novas = 0
        self.falhas = 0  # sem resposta do resolvedor
        self.inconclusivas = 0  # respondeu, mas sem confirmar a norma

    def __call__(self, tipo_urn: str, numero: str, ano: int) -> date | None:
        urn = urn_norma(tipo_urn, numero, ano)
        if urn not in self.respostas:
            if self._rede is None or urn in self._sem_resposta:
                return None
            titulo = self._rede.titulo(urn)
            if titulo is None:
                self._sem_resposta.add(urn)
                self.falhas += 1
                return None
            if data_no_titulo(titulo, tipo_urn, numero, ano) is None:
                self._sem_resposta.add(urn)
                self.inconclusivas += 1
                return None
            self.respostas[urn] = {
                "titulo": titulo[:200],
                "consultado_em": today_in_brazil().isoformat(),
            }
            self.novas += 1
        return data_no_titulo(self.respostas[urn]["titulo"], tipo_urn, numero, ano)

    def gravar(self) -> None:
        self._caminho.parent.mkdir(parents=True, exist_ok=True)
        self._caminho.write_text(
            json.dumps(dict(sorted(self.respostas.items())), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


class ConsultaNormasLexml:
    """`ConsultaNormas` do validador (RN-402, passo 1) sobre uma `ConsultaLexml`.

    Só leis têm consulta por enquanto; outro tipo, norma sem ano, resposta inconclusiva ou
    falha na consulta devolvem None, que o validador trata como LexML indisponível (passo 1c).
    """

    def __init__(self, consulta: ConsultaLexml) -> None:
        self._consulta = consulta

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        if tipo is not TipoDiploma.LEI:
            return None
        try:
            return self._consulta.consultar_lei(numero, ano).existe
        except Exception:  # RN-503: falha na consulta não decide nada
            return None


class NormLookup(Protocol):
    """Shape of `validator.validador.ConsultaNormas`, repeated here so `base` does not import
    `validator`.
    None: unavailable or inconclusive (RN-402, 1c)."""

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None: ...


class MemoizedNormLookup:
    """Keeps the LexML answers in memory (type, number and year only; no text). An inconclusive
    answer is not kept, so the next citation asks again."""

    def __init__(self, lookup: NormLookup) -> None:
        self._lookup = lookup
        self._memo: dict[tuple[TipoDiploma, int, int], bool | None] = {}

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        key = (tipo, numero, ano)
        if key not in self._memo:
            answer = self._lookup.existe(tipo, numero, ano)
            if answer is None:
                return None
            self._memo[key] = answer
        return self._memo[key]


class NoNormLookup:
    """LexML turned off (`IPSIS_CONSULTAR_LEXML=0`): every answer is inconclusive (RN-402, 1c)."""

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        return None
