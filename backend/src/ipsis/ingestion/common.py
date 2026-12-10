"""Types shared by the two ingestion adapters (normas.leg.br tree and Planalto HTML).

The fields of `IngestionReport` are in English; the keys of `dados/base/relatorio_ingestao.json`
keep their Portuguese names, mapped in `REPORT_KEYS`.
"""

import re
from dataclasses import dataclass, field, fields
from datetime import date
from typing import Any

from ipsis.domain import AmendmentBlock, Provision, StatuteType

_ROMAN = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_ROMAN_VALUES = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


class DivergentMetadata(ValueError):
    """RN-103: the source metadata do not match the catalog; the ingestion stops."""


@dataclass(frozen=True, slots=True)
class SourceMetadata:
    """The statute's metadata as they came from the source (RN-103)."""

    urn: str
    type: StatuteType | None
    number: int | None
    enacted_on: date
    repealed: bool
    name: str


@dataclass(slots=True)
class IngestionReport:
    """Counts and problems of one ingestion; goes to `dados/base/relatorio_ingestao.json`."""

    statute_id: str
    total_provisions: int = 0
    by_level: dict[str, int] = field(default_factory=dict)
    by_status: dict[str, int] = field(default_factory=dict)
    ignored_judicial_versions: int = 0
    excluded_mp: list[str] = field(default_factory=list)
    suppressions_outside_mp: list[str] = field(default_factory=list)
    no_amendment_date: list[str] = field(default_factory=list)
    # RN-107: amending norm (as in the source) → date read from LexML, when the source only has
    # the year.
    dates_from_lexml: dict[str, str] = field(default_factory=dict)
    missing_labels: list[str] = field(default_factory=list)
    repealed_with_children_in_force: list[str] = field(default_factory=list)
    article_caput_conflicts: list[str] = field(default_factory=list)
    moved: list[str] = field(default_factory=list)
    mp_repeated_by_law: list[str] = field(default_factory=list)
    in_amendment_blocks: list[str] = field(default_factory=list)
    # Planalto adapter only (stage 2b): repeated label (the last occurrence prevails) and page
    # lines that are not a provision, by category.
    repeated_labels: list[str] = field(default_factory=list)
    lines_outside_provisions: dict[str, int] = field(default_factory=dict)
    in_force_without_text: list[str] = field(default_factory=list)
    corrected_labels: list[str] = field(default_factory=list)
    # Annotation with a mistyped year, corrected by the table
    # `planalto_html.tables.ANNOTATION_CORRECTIONS`.
    corrected_annotations: list[str] = field(default_factory=list)
    missing_articles: list[int] = field(default_factory=list)
    # Provisions missing from the sequence of their siblings (clause, paragraph, subclause, item).
    sequence_gaps: list[str] = field(default_factory=list)
    # Label without an ID in RN-303 (e.g. the double suffix "359-M-A"): left out with its
    # children.
    labels_outside_rn303: list[str] = field(default_factory=list)
    # Provisions followed by a table (see `planalto_html.tables.UNLABELED`): the table is left out.
    tables_left_out: list[str] = field(default_factory=list)
    # RN-106: "Parágrafo único" right before the "§ 1º" that renumbered it; only the § 1º stays.
    renumbered_sole_paragraphs: list[str] = field(default_factory=list)
    # RN-105 v1.7: provisions the source puts in a hierarchy outside RN-303 (e.g. clauses inside
    # a subclause), kept at the nearest level: ID in the base → position in the source.
    nonstandard_structure: dict[str, str] = field(default_factory=dict)
    # Informative, not a gap: provisions whose restoration annotation leads to the original
    # wording (RN-107: empty fields). See `planalto_html.tables.RESTORATIONS`.
    restored_original_wording: int = 0
    errors: list[str] = field(default_factory=list)


# Field of `IngestionReport` → key in `relatorio_ingestao.json` (unchanged data contract).
REPORT_KEYS: dict[str, str] = {
    "statute_id": "diploma_id",
    "total_provisions": "total_dispositivos",
    "by_level": "por_nivel",
    "by_status": "por_status",
    "ignored_judicial_versions": "versoes_judiciais_ignoradas",
    "excluded_mp": "excluidos_mp",
    "suppressions_outside_mp": "supressoes_fora_de_mp",
    "no_amendment_date": "sem_data_alteracao",
    "dates_from_lexml": "datas_pelo_lexml",
    "missing_labels": "rotulos_ausentes",
    "repealed_with_children_in_force": "revogados_com_filhos_vigentes",
    "article_caput_conflicts": "conflitos_artigo_caput",
    "moved": "deslocados",
    "mp_repeated_by_law": "mp_repetidas_pela_lei",
    "in_amendment_blocks": "em_blocos_de_alteracao",
    "repeated_labels": "rotulos_repetidos",
    "lines_outside_provisions": "linhas_fora_de_dispositivo",
    "in_force_without_text": "vigentes_sem_texto",
    "corrected_labels": "rotulos_corrigidos",
    "corrected_annotations": "anotacoes_corrigidas",
    "missing_articles": "artigos_ausentes",
    "sequence_gaps": "lacunas_de_sequencia",
    "labels_outside_rn303": "rotulos_fora_da_rn303",
    "tables_left_out": "tabelas_fora",
    "renumbered_sole_paragraphs": "paragrafos_unicos_renumerados",
    "nonstandard_structure": "estrutura_fora_do_padrao",
    "restored_original_wording": "redacao_original_restaurada",
    "errors": "erros",
}


def report_to_dict(report: IngestionReport) -> dict[str, Any]:
    """The report with the keys of `relatorio_ingestao.json`, in field order. A field without a
    key raises, so a new field cannot reach the file with an English key by accident."""
    names = [f.name for f in fields(report)]
    if set(names) != set(REPORT_KEYS):
        raise ValueError("IngestionReport fields and REPORT_KEYS differ")
    return {REPORT_KEYS[n]: _copy(getattr(report, n)) for n in names}


def _copy(value: Any) -> Any:
    """Same deep copy `dataclasses.asdict` makes of the report's lists and dicts."""
    if isinstance(value, list):
        return [_copy(v) for v in value]
    if isinstance(value, dict):
        return {k: _copy(v) for k, v in value.items()}
    return value


@dataclass(frozen=True, slots=True)
class ConversionResult:
    metadata: SourceMetadata
    provisions: list[Provision]
    report: IngestionReport
    blocks: list[AmendmentBlock] = field(default_factory=list)


def roman_to_int(roman: str) -> int | None:
    """RN-304: converts a valid Roman numeral; an invalid one returns None."""
    if not roman or not _ROMAN.match(roman):
        return None
    total = 0
    for symbol, following in zip(roman, [*roman[1:], ""], strict=True):
        value = _ROMAN_VALUES[symbol]
        total += -value if following and _ROMAN_VALUES[following] > value else value
    return total
