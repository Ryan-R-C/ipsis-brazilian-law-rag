"""Metadata of the statute (RN-103): from normas.leg.br, checked against the page heading."""

import re
from datetime import date

from ipsis.domain import StatuteType
from ipsis.ingestion.catalog import CatalogEntry
from ipsis.ingestion.common import DivergentMetadata, SourceMetadata
from ipsis.ingestion.planalto_html.annotations import MONTHS
from ipsis.ingestion.planalto_html.page import Line

_URN_TYPES = {
    "constituicao": StatuteType.CONSTITUTION,
    "lei": StatuteType.LAW,
    "lei.complementar": StatuteType.COMPLEMENTARY_LAW,
    "decreto.lei": StatuteType.DECREE_LAW,
}
_HEADING = re.compile(
    r"^(LEI|DECRETO-LEI|DECRETO\s+LEI|LEI\s+COMPLEMENTAR)\s+N\s*[ºo°]?\.?\s*([\d.]+)\s*,?\s*"
    r"DE\s+(\d{1,2})[º°o]?\s+DE\s+([A-ZÇ]+)\s+DE\s+(\d{4})",
    re.IGNORECASE,
)
_HEADING_TYPES = {
    "LEI": StatuteType.LAW,
    "DECRETO-LEI": StatuteType.DECREE_LAW,
    "DECRETO LEI": StatuteType.DECREE_LAW,
    "LEI COMPLEMENTAR": StatuteType.COMPLEMENTARY_LAW,
}


def normas_metadata(raw: dict[str, object]) -> SourceMetadata:
    """RN-103: URN, type, number, date and status from the normas.leg.br metadata.

    The type comes from the URN segment: for the repealed ones, the source has
    `legislationType` as text ("Lei Ordinária"), not as the type URN.
    """
    urn = str(raw["legislationIdentifier"])
    m = re.match(r"^urn:lex:br:federal:([a-z.]+):(\d{4}-\d{2}-\d{2});(\d+)$", urn)
    if not m:
        raise DivergentMetadata(f"URN fora do padrão esperado: {urn!r}")
    statute_type = _URN_TYPES.get(m.group(1))
    return SourceMetadata(
        urn=urn,
        type=statute_type,
        number=int(m.group(3)) if statute_type is not StatuteType.CONSTITUTION else None,
        enacted_on=date.fromisoformat(str(raw["legislationDate"])),
        repealed=raw.get("legislationLegalForce") == "NotInForce",
        name=str(raw.get("headline") or raw.get("name") or ""),
    )


def check_heading(lines: list[Line], entry: CatalogEntry) -> None:
    """RN-103: the page heading ("LEI Nº …, DE … DE … DE …") matches the catalog."""
    for line in lines[:80]:
        m = _HEADING.match(line.completo)
        if not m:
            continue
        statute_type = _HEADING_TYPES.get(re.sub(r"\s+", " ", m.group(1).upper()))
        number = int(m.group(2).replace(".", ""))
        month = MONTHS.get(m.group(4).lower())
        statute_date = date(int(m.group(5)), month, int(m.group(3))) if month else None
        differences = [
            f"{c}: catálogo={e!r}, epígrafe={o!r}"
            for c, e, o in (
                ("tipo", entry.type, statute_type),
                ("numero", entry.number, number),
                ("data", entry.enacted_on, statute_date),
            )
            if e != o
        ]
        if differences:
            raise DivergentMetadata(f"{entry.id}: " + "; ".join(differences))
        return
    raise DivergentMetadata(f"{entry.id}: epígrafe não encontrada na página")
