"""Type, number and year of the statutes of RN-101 and RN-102, for resolution by number (RN-301).

Transcribes the RN tables (it is not law text). The ingested statutes are checked against
`diplomas.json` by a test.
"""

from dataclasses import dataclass

from ipsis.domain import StatuteType


@dataclass(frozen=True, slots=True)
class StatuteIdentity:
    id: str
    type: StatuteType
    number: int | None
    year: int


RN_STATUTES: tuple[StatuteIdentity, ...] = (
    StatuteIdentity("CF", StatuteType.CONSTITUTION, None, 1988),
    StatuteIdentity("CC", StatuteType.LAW, 10406, 2002),
    StatuteIdentity("CPC", StatuteType.LAW, 13105, 2015),
    StatuteIdentity("CP", StatuteType.DECREE_LAW, 2848, 1940),
    StatuteIdentity("CPP", StatuteType.DECREE_LAW, 3689, 1941),
    StatuteIdentity("CLT", StatuteType.DECREE_LAW, 5452, 1943),
    StatuteIdentity("CDC", StatuteType.LAW, 8078, 1990),
    StatuteIdentity("CTN", StatuteType.LAW, 5172, 1966),
    StatuteIdentity("ECA", StatuteType.LAW, 8069, 1990),
    StatuteIdentity("LGPD", StatuteType.LAW, 13709, 2018),
    StatuteIdentity("CPC_1973", StatuteType.LAW, 5869, 1973),
    StatuteIdentity("CC_1916", StatuteType.LAW, 3071, 1916),
)

# RN-102: statutes for diagnosis only, repealed (RN-402, step 2).
REPEALED_STATUTES = frozenset({"CPC_1973", "CC_1916"})

# RN-101: the statutes in force, in the order of the RN table (candidates of RN-402, step 1e).
RN_101_ORDER: tuple[str, ...] = tuple(d.id for d in RN_STATUTES if d.id not in REPEALED_STATUTES)


def statutes_by_number(type_: StatuteType, number: int, year: int | None) -> list[str]:
    """RN-301: IDs of the RN-101/102 statutes with this type and number (and year, if given)."""
    return [
        d.id
        for d in RN_STATUTES
        if d.type is type_ and d.number == number and (year is None or d.year == year)
    ]
