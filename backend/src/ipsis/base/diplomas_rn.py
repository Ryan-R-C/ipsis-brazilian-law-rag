"""Tipo, número e ano dos diplomas das RN-101 e RN-102, para a resolução por número (RN-301).

Transcreve as tabelas das RN (não é texto de lei). Os diplomas já ingeridos são conferidos contra
`diplomas.json` por teste; os da etapa 2b ainda dependem só das RN.
"""

from dataclasses import dataclass

from ipsis.dominio import TipoDiploma


@dataclass(frozen=True, slots=True)
class IdentificacaoDiploma:
    id: str
    tipo: TipoDiploma
    numero: int | None
    ano: int


DIPLOMAS_RN: tuple[IdentificacaoDiploma, ...] = (
    IdentificacaoDiploma("CF", TipoDiploma.CONSTITUICAO, None, 1988),
    IdentificacaoDiploma("CC", TipoDiploma.LEI, 10406, 2002),
    IdentificacaoDiploma("CPC", TipoDiploma.LEI, 13105, 2015),
    IdentificacaoDiploma("CP", TipoDiploma.DECRETO_LEI, 2848, 1940),
    IdentificacaoDiploma("CPP", TipoDiploma.DECRETO_LEI, 3689, 1941),
    IdentificacaoDiploma("CLT", TipoDiploma.DECRETO_LEI, 5452, 1943),
    IdentificacaoDiploma("CDC", TipoDiploma.LEI, 8078, 1990),
    IdentificacaoDiploma("CTN", TipoDiploma.LEI, 5172, 1966),
    IdentificacaoDiploma("ECA", TipoDiploma.LEI, 8069, 1990),
    IdentificacaoDiploma("LGPD", TipoDiploma.LEI, 13709, 2018),
    IdentificacaoDiploma("CPC_1973", TipoDiploma.LEI, 5869, 1973),
    IdentificacaoDiploma("CC_1916", TipoDiploma.LEI, 3071, 1916),
)

# RN-102: diplomas só para diagnóstico, revogados (RN-402, passo 2).
DIPLOMAS_REVOGADOS = frozenset({"CPC_1973", "CC_1916"})

# RN-101: the statutes in force, in the order of the RN table (candidates of RN-402, step 1e).
RN_101_ORDER: tuple[str, ...] = tuple(d.id for d in DIPLOMAS_RN if d.id not in DIPLOMAS_REVOGADOS)


def diplomas_por_numero(tipo: TipoDiploma, numero: int, ano: int | None) -> list[str]:
    """RN-301: IDs dos diplomas das RN-101/102 com esse tipo e número (e ano, se informado)."""
    return [
        d.id
        for d in DIPLOMAS_RN
        if d.tipo is tipo and d.numero == numero and (ano is None or d.ano == ano)
    ]
