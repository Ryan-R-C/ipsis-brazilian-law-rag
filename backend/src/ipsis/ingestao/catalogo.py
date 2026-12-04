"""Catálogo dos diplomas da base (RN-101 e RN-102).

Os valores esperados (tipo, número, data) transcrevem as tabelas das RN e são conferidos contra
os metadados da fonte na ingestão (RN-103). A `urn_consulta` é só a chave usada para pedir o
diploma à fonte; a URN gravada na base é sempre a que a fonte devolve.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from urllib.parse import quote

from ipsis.dominio import TipoDiploma

FONTE_NORMAS = "normas.leg.br (Senado Federal)"
_URL_API_NORMAS = "https://normas.leg.br/api/public/normas?urn={urn}&tipo_documento=maior-detalhe"


class Adaptador(StrEnum):
    """Formato da fonte: árvore estruturada do normas.leg.br (etapa 1) ou HTML (etapa 2)."""

    ARVORE_NORMAS = "ARVORE_NORMAS"


@dataclass(frozen=True, slots=True)
class EntradaCatalogo:
    """Um diploma esperado na base, como descrito nas RN-101 e RN-102."""

    id: str
    nome: str
    tipo: TipoDiploma
    numero: int | None
    data: date
    revogado: bool
    urn_consulta: str
    adaptador: Adaptador
    fonte: str = FONTE_NORMAS

    @property
    def url(self) -> str:
        return _URL_API_NORMAS.format(urn=quote(self.urn_consulta, safe=":;"))


CATALOGO: dict[str, EntradaCatalogo] = {
    "CC": EntradaCatalogo(
        id="CC",
        nome="Código Civil",
        tipo=TipoDiploma.LEI,
        numero=10406,
        data=date(2002, 1, 10),
        revogado=False,
        urn_consulta="urn:lex:br:federal:lei:2002-01-10;10406",
        adaptador=Adaptador.ARVORE_NORMAS,
    ),
    "CF": EntradaCatalogo(
        id="CF",
        nome="Constituição da República Federativa do Brasil",
        tipo=TipoDiploma.CONSTITUICAO,
        numero=None,
        data=date(1988, 10, 5),
        revogado=False,
        urn_consulta="urn:lex:br:federal:constituicao:1988-10-05;1988",
        adaptador=Adaptador.ARVORE_NORMAS,
    ),
    "CPC": EntradaCatalogo(
        id="CPC",
        nome="Código de Processo Civil",
        tipo=TipoDiploma.LEI,
        numero=13105,
        data=date(2015, 3, 16),
        revogado=False,
        urn_consulta="urn:lex:br:federal:lei:2015-03-16;13105",
        adaptador=Adaptador.ARVORE_NORMAS,
    ),
    "LGPD": EntradaCatalogo(
        id="LGPD",
        nome="Lei Geral de Proteção de Dados Pessoais",
        tipo=TipoDiploma.LEI,
        numero=13709,
        data=date(2018, 8, 14),
        revogado=False,
        urn_consulta="urn:lex:br:federal:lei:2018-08-14;13709",
        adaptador=Adaptador.ARVORE_NORMAS,
    ),
}
