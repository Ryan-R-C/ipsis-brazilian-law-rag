"""Metadata of the statute (RN-103): from normas.leg.br, checked against the page heading."""

import re
from datetime import date

from ipsis.domain import TipoDiploma
from ipsis.ingestion.catalogo import EntradaCatalogo
from ipsis.ingestion.common import MetadadosDivergentes, MetadadosFonte
from ipsis.ingestion.planalto_html.annotations import MONTHS
from ipsis.ingestion.planalto_html.page import Linha

_URN_TYPES = {
    "constituicao": TipoDiploma.CONSTITUICAO,
    "lei": TipoDiploma.LEI,
    "lei.complementar": TipoDiploma.LEI_COMPLEMENTAR,
    "decreto.lei": TipoDiploma.DECRETO_LEI,
}
_HEADING = re.compile(
    r"^(LEI|DECRETO-LEI|DECRETO\s+LEI|LEI\s+COMPLEMENTAR)\s+N\s*[ºo°]?\.?\s*([\d.]+)\s*,?\s*"
    r"DE\s+(\d{1,2})[º°o]?\s+DE\s+([A-ZÇ]+)\s+DE\s+(\d{4})",
    re.IGNORECASE,
)
_HEADING_TYPES = {
    "LEI": TipoDiploma.LEI,
    "DECRETO-LEI": TipoDiploma.DECRETO_LEI,
    "DECRETO LEI": TipoDiploma.DECRETO_LEI,
    "LEI COMPLEMENTAR": TipoDiploma.LEI_COMPLEMENTAR,
}


def metadados_normas(bruto: dict[str, object]) -> MetadadosFonte:
    """RN-103: URN, type, number, date and status from the normas.leg.br metadata.

    The type comes from the URN segment: for the repealed ones, the source has
    `legislationType` as text ("Lei Ordinária"), not as the type URN.
    """
    urn = str(bruto["legislationIdentifier"])
    m = re.match(r"^urn:lex:br:federal:([a-z.]+):(\d{4}-\d{2}-\d{2});(\d+)$", urn)
    if not m:
        raise MetadadosDivergentes(f"URN fora do padrão esperado: {urn!r}")
    statute_type = _URN_TYPES.get(m.group(1))
    return MetadadosFonte(
        urn=urn,
        tipo=statute_type,
        numero=int(m.group(3)) if statute_type is not TipoDiploma.CONSTITUICAO else None,
        data=date.fromisoformat(str(bruto["legislationDate"])),
        revogado=bruto.get("legislationLegalForce") == "NotInForce",
        nome=str(bruto.get("headline") or bruto.get("name") or ""),
    )


def conferir_epigrafe(linhas: list[Linha], entrada: EntradaCatalogo) -> None:
    """RN-103: the page heading ("LEI Nº …, DE … DE … DE …") matches the catalog."""
    for line in linhas[:80]:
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
                ("tipo", entrada.tipo, statute_type),
                ("numero", entrada.numero, number),
                ("data", entrada.data, statute_date),
            )
            if e != o
        ]
        if differences:
            raise MetadadosDivergentes(f"{entrada.id}: " + "; ".join(differences))
        return
    raise MetadadosDivergentes(f"{entrada.id}: epígrafe não encontrada na página")
