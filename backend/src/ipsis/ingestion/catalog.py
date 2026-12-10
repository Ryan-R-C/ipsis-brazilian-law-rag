"""Catalog of the statutes in the base (RN-101 and RN-102).

The expected values (type, number, date) transcribe the RN tables and are checked against the
source metadata during ingestion (RN-103). The `query_urn` is only the key used to ask the
source for the statute; the URN written to the base is always the one the source returns.
"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from urllib.parse import quote

from ipsis.domain import StatuteType

NORMAS_SOURCE = "normas.leg.br (Senado Federal)"
PLANALTO_SOURCE = "Planalto (Presidência da República)"
_NORMAS_API_URL = "https://normas.leg.br/api/public/normas?urn={urn}&tipo_documento=maior-detalhe"


class Adapter(StrEnum):
    """Source format: the normas.leg.br tree (stages 1 and 2a) or the Planalto HTML (2b)."""

    NORMAS_TREE = "ARVORE_NORMAS"
    PLANALTO_HTML = "HTML_PLANALTO"


@dataclass(frozen=True, slots=True)
class CatalogEntry:
    """A statute expected in the base, as described in RN-101 and RN-102."""

    id: str
    name: str
    type: StatuteType
    number: int | None
    enacted_on: date
    repealed: bool
    query_urn: str
    adapter: Adapter
    source: str = NORMAS_SOURCE
    # Planalto HTML (stage 2b): the compiled page and, if the statute's articles do not start at
    # the page's first "Art. 1º", the line from which they start.
    planalto_url: str | None = None
    planalto_start: str | None = None

    @property
    def url(self) -> str:
        """URL of the text source (RN-104)."""
        if self.adapter is Adapter.PLANALTO_HTML:
            assert self.planalto_url is not None
            return self.planalto_url
        return self.metadata_url

    @property
    def metadata_url(self) -> str:
        """URL of the normas.leg.br metadata (RN-103): URN, type, number, date and status."""
        return _NORMAS_API_URL.format(urn=quote(self.query_urn, safe=":;"))


CATALOG: dict[str, CatalogEntry] = {
    "CC": CatalogEntry(
        id="CC",
        name="Código Civil",
        type=StatuteType.LAW,
        number=10406,
        enacted_on=date(2002, 1, 10),
        repealed=False,
        query_urn="urn:lex:br:federal:lei:2002-01-10;10406",
        adapter=Adapter.NORMAS_TREE,
    ),
    "CF": CatalogEntry(
        id="CF",
        name="Constituição da República Federativa do Brasil",
        type=StatuteType.CONSTITUTION,
        number=None,
        enacted_on=date(1988, 10, 5),
        repealed=False,
        query_urn="urn:lex:br:federal:constituicao:1988-10-05;1988",
        adapter=Adapter.NORMAS_TREE,
    ),
    "CPC": CatalogEntry(
        id="CPC",
        name="Código de Processo Civil",
        type=StatuteType.LAW,
        number=13105,
        enacted_on=date(2015, 3, 16),
        repealed=False,
        query_urn="urn:lex:br:federal:lei:2015-03-16;13105",
        adapter=Adapter.NORMAS_TREE,
    ),
    "LGPD": CatalogEntry(
        id="LGPD",
        name="Lei Geral de Proteção de Dados Pessoais",
        type=StatuteType.LAW,
        number=13709,
        enacted_on=date(2018, 8, 14),
        repealed=False,
        query_urn="urn:lex:br:federal:lei:2018-08-14;13709",
        adapter=Adapter.NORMAS_TREE,
    ),
}


def _planalto(
    id_: str,
    name: str,
    type: StatuteType,
    number: int,
    enacted_on: date,
    path: str,
    *,
    repealed: bool = False,
    start: str | None = None,
) -> CatalogEntry:
    segment = {StatuteType.LAW: "lei", StatuteType.DECREE_LAW: "decreto.lei"}[type]
    return CatalogEntry(
        id=id_,
        name=name,
        type=type,
        number=number,
        enacted_on=enacted_on,
        repealed=repealed,
        query_urn=f"urn:lex:br:federal:{segment}:{enacted_on.isoformat()};{number}",
        adapter=Adapter.PLANALTO_HTML,
        source=PLANALTO_SOURCE,
        planalto_url=f"https://www.planalto.gov.br/ccivil_03/{path}",
        planalto_start=start,
    )


# Stage 2b: the statutes without a tree in normas.leg.br, from the Planalto compiled HTML.
CATALOG.update(
    {
        e.id: e
        for e in (
            _planalto(
                "CP",
                "Código Penal",
                StatuteType.DECREE_LAW,
                2848,
                date(1940, 12, 7),
                "decreto-lei/del2848compilado.htm",
            ),
            _planalto(
                "CPP",
                "Código de Processo Penal",
                StatuteType.DECREE_LAW,
                3689,
                date(1941, 10, 3),
                "decreto-lei/del3689compilado.htm",
            ),
            _planalto(
                "CLT",
                "Consolidação das Leis do Trabalho",
                StatuteType.DECREE_LAW,
                5452,
                date(1943, 5, 1),
                "decreto-lei/del5452compilado.htm",
                # The decree-law has its own arts. 1º and 2º; the CLT comes after, as an annex.
                start="CONSOLIDAÇÃO DAS LEIS DO TRABALHO",
            ),
            _planalto(
                "CDC",
                "Código de Defesa do Consumidor",
                StatuteType.LAW,
                8078,
                date(1990, 9, 11),
                "leis/l8078compilado.htm",
            ),
            _planalto(
                "CTN",
                "Código Tributário Nacional",
                StatuteType.LAW,
                5172,
                date(1966, 10, 25),
                "leis/l5172compilado.htm",
            ),
            _planalto(
                "ECA",
                "Estatuto da Criança e do Adolescente",
                StatuteType.LAW,
                8069,
                date(1990, 7, 13),
                "leis/l8069compilado.htm",
            ),
            _planalto(
                "CPC_1973",
                "Código de Processo Civil de 1973",
                StatuteType.LAW,
                5869,
                date(1973, 1, 11),
                "leis/l5869.htm",
                repealed=True,
            ),
            _planalto(
                "CC_1916",
                "Código Civil de 1916",
                StatuteType.LAW,
                3071,
                date(1916, 1, 1),
                "leis/l3071.htm",
                repealed=True,
                # The law starts with the Introduction, with its own arts. 1º to 21; the Code comes
                # after.
                start="PARTE GERAL",
            ),
        )
    }
)
