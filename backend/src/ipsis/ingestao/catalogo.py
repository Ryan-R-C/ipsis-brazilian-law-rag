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
FONTE_PLANALTO = "Planalto (Presidência da República)"
_URL_API_NORMAS = "https://normas.leg.br/api/public/normas?urn={urn}&tipo_documento=maior-detalhe"


class Adaptador(StrEnum):
    """Formato da fonte: árvore do normas.leg.br (etapas 1 e 2a) ou HTML do Planalto (2b)."""

    ARVORE_NORMAS = "ARVORE_NORMAS"
    HTML_PLANALTO = "HTML_PLANALTO"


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
    # HTML do Planalto (etapa 2b): página compilada e, se o articulado do diploma não começar no
    # primeiro "Art. 1º" da página, a linha a partir da qual ele começa.
    url_planalto: str | None = None
    planalto_inicio: str | None = None

    @property
    def url(self) -> str:
        """URL da fonte do texto (RN-104)."""
        if self.adaptador is Adaptador.HTML_PLANALTO:
            assert self.url_planalto is not None
            return self.url_planalto
        return self.url_metadados

    @property
    def url_metadados(self) -> str:
        """URL dos metadados no normas.leg.br (RN-103): URN, tipo, número, data e situação."""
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


def _planalto(
    id_: str,
    nome: str,
    tipo: TipoDiploma,
    numero: int,
    data: date,
    caminho: str,
    *,
    revogado: bool = False,
    inicio: str | None = None,
) -> EntradaCatalogo:
    segmento = {TipoDiploma.LEI: "lei", TipoDiploma.DECRETO_LEI: "decreto.lei"}[tipo]
    return EntradaCatalogo(
        id=id_,
        nome=nome,
        tipo=tipo,
        numero=numero,
        data=data,
        revogado=revogado,
        urn_consulta=f"urn:lex:br:federal:{segmento}:{data.isoformat()};{numero}",
        adaptador=Adaptador.HTML_PLANALTO,
        fonte=FONTE_PLANALTO,
        url_planalto=f"https://www.planalto.gov.br/ccivil_03/{caminho}",
        planalto_inicio=inicio,
    )


# Etapa 2b: os diplomas sem árvore no normas.leg.br, pelo HTML compilado do Planalto.
CATALOGO.update(
    {
        e.id: e
        for e in (
            _planalto(
                "CP",
                "Código Penal",
                TipoDiploma.DECRETO_LEI,
                2848,
                date(1940, 12, 7),
                "decreto-lei/del2848compilado.htm",
            ),
            _planalto(
                "CPP",
                "Código de Processo Penal",
                TipoDiploma.DECRETO_LEI,
                3689,
                date(1941, 10, 3),
                "decreto-lei/del3689compilado.htm",
            ),
            _planalto(
                "CLT",
                "Consolidação das Leis do Trabalho",
                TipoDiploma.DECRETO_LEI,
                5452,
                date(1943, 5, 1),
                "decreto-lei/del5452compilado.htm",
                # O decreto-lei tem os próprios arts. 1º e 2º; a CLT vem depois, como anexo.
                inicio="CONSOLIDAÇÃO DAS LEIS DO TRABALHO",
            ),
            _planalto(
                "CDC",
                "Código de Defesa do Consumidor",
                TipoDiploma.LEI,
                8078,
                date(1990, 9, 11),
                "leis/l8078compilado.htm",
            ),
            _planalto(
                "CTN",
                "Código Tributário Nacional",
                TipoDiploma.LEI,
                5172,
                date(1966, 10, 25),
                "leis/l5172compilado.htm",
            ),
            _planalto(
                "ECA",
                "Estatuto da Criança e do Adolescente",
                TipoDiploma.LEI,
                8069,
                date(1990, 7, 13),
                "leis/l8069compilado.htm",
            ),
            _planalto(
                "CPC_1973",
                "Código de Processo Civil de 1973",
                TipoDiploma.LEI,
                5869,
                date(1973, 1, 11),
                "leis/l5869.htm",
                revogado=True,
            ),
            _planalto(
                "CC_1916",
                "Código Civil de 1916",
                TipoDiploma.LEI,
                3071,
                date(1916, 1, 1),
                "leis/l3071.htm",
                revogado=True,
                # A lei começa pela Introdução, com arts. 1º a 21 próprios; o Código vem depois.
                inicio="PARTE GERAL",
            ),
        )
    }
)
