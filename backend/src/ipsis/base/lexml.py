"""Consulta ao LexML: T1 e FORA_DA_BASE do gerador (RN-803) e do validador (RN-402, passo 1).

Usa o resolvedor de URN (`/urn/urn:lex:br:federal:lei:{ano};{numero}`): a busca SRU do LexML
cai na verificação anti-robô a partir da nuvem, mas o resolvedor responde (achado de 01/12/2026).
As respostas ficam guardadas para que o conjunto seja regenerado sem rede (RN-806).
"""

import json
import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol

import httpx

from ipsis.dominio import TipoDiploma
from ipsis.ingestao.coleta import exigir_fonte_oficial, hoje_no_brasil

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

    def __init__(self, cliente: httpx.Client | None = None) -> None:
        self._cliente = cliente or httpx.Client(timeout=60.0, follow_redirects=True)

    def consultar_lei(self, numero: int, ano: int) -> RespostaLexml:
        urn = urn_lei(numero, ano)
        url = URL_RESOLVER + urn
        exigir_fonte_oficial(url)
        resposta = self._cliente.get(url)
        resposta.raise_for_status()
        return interpretar(urn, numero, ano, resposta.text, hoje_no_brasil())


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
