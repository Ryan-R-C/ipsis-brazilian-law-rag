"""Adapter for the compiled HTML of the Planalto (stage 2b).

Converts the compiled page of a statute into the provisions of the base: RN-102, RN-103
(heading check), RN-105 (granularity and amendment blocks), RN-106 (status), RN-107 (last
amendment) and RN-303 (canonical ID).

Decisions of stage 2b (03/12/2026, with the user):
- Source of the text: the Planalto HTML, downloaded by the user and versioned in `dados/fontes/`
  (Planalto refuses connections from the cloud). URN, type, number and date come from the
  normas.leg.br metadata (RN-103) and are also checked against the HTML heading.
- The file declares no charset: decoding is strict cp1252.
- The same label appears more than once (old wording struck through, new one right after): the
  last occurrence prevails. In statutes in force, struck-through text is ignored. In the
  repealed ones (RN-102), the whole statute is struck through: the strike is ignored and the
  last occurrence of each label prevails.

Modules, by responsibility:
- `page`: strict cp1252 decoding and the page split into lines (`html.parser`, line by line);
- `labels`: labels of the provisions (RN-303), including the collective ones;
- `annotations`: source annotations, their kind and date (RN-106, RN-107);
- `metadata`: normas.leg.br metadata and the heading check (RN-103);
- `tables`: the closed, named tables (`UNLABELED`, `LABEL_CORRECTIONS`,
  `ANNOTATION_CORRECTIONS`, `RESTORATIONS`);
- `converter`: the line-by-line conversion into nodes;
- `provisions`: from nodes to `Dispositivo`, and the report checks at the end.
"""

from ipsis.ingestion.planalto_html.annotations import (
    Annotation,
    LexmlDates,
    norm_for_lexml,
    read_annotations,
)
from ipsis.ingestion.planalto_html.converter import convert_planalto
from ipsis.ingestion.planalto_html.labels import Label, read_label
from ipsis.ingestion.planalto_html.metadata import check_heading, normas_metadata
from ipsis.ingestion.planalto_html.page import (
    ENCODING,
    Line,
    clean,
    decode,
    page_lines,
)
from ipsis.ingestion.planalto_html.tables import (
    ANNOTATION_CORRECTIONS,
    LABEL_CORRECTIONS,
    RESTORATIONS,
    UNLABELED,
    Restoration,
)

__all__ = [
    "ANNOTATION_CORRECTIONS",
    "ENCODING",
    "LABEL_CORRECTIONS",
    "RESTORATIONS",
    "UNLABELED",
    "Annotation",
    "Label",
    "LexmlDates",
    "Line",
    "Restoration",
    "check_heading",
    "clean",
    "convert_planalto",
    "decode",
    "norm_for_lexml",
    "normas_metadata",
    "page_lines",
    "read_annotations",
    "read_label",
]
