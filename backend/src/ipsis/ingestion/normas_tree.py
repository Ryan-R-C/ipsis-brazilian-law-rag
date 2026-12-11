"""Adapter for the structured tree of normas.leg.br (public API, `tipo_documento=maior-detalhe`).

Converts the source's JSON-LD tree into the provisions of the base: RN-103 (metadata), RN-105
(granularity), RN-106 (status), RN-107 (last amendment), RN-108 (text in force only) and RN-303
(canonical ID).

Ingestion decisions (30/11/2026, with the user):
- Versions produced by a court decision are ignored (RN-106); a node with only that kind of
  version becomes an error in the report.
- Nodes of a provisional measure that lapsed or was converted into law (identifier with ",mpv-"
  and an effective suppression version) are excluded and counted in the report; each excluded
  descendant must also be a suppressed MP node.
- The canonical ID comes from the label in force (the source keeps the old identifier after a
  renumbering).
- The text has no annotations; the source notes (`publisherNote`) go to `annotations`.

Stage 2 decisions (01/12/2026, RN v1.3):
- A version type the adapter does not know is refused.
- Move (e.g. EC 80 in the CF): the old node ("suppressed by movement") leaves the base and is
  counted; the new node inherits the old one's history, and the move does not count as an
  amendment.
- An MP node still in force repeated, with the same text, by a node of the conversion law: the
  law's node stays and the case is counted; with a different text, error.
- A rejected veto counts as wording given by the vetoed law; a rectification, by the rectified
  norm.
- An amendment block (text of another norm that the provision amends) stays out of the base, is
  counted and kept apart (RN-105 v1.4); the provision that makes the amendment stays, with its
  own text.

Principle (RN-503 applied to ingestion): the adapter does not settle on its own what the RN do
not define. Those cases become errors in the report, and the pipeline does not write the base
while there is an error.
"""

import html
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from ipsis.domain import (
    AmendmentBlock,
    Provision,
    ProvisionLevel,
    ProvisionStatus,
    StatuteType,
)
from ipsis.ingestion.catalog import CatalogEntry
from ipsis.ingestion.common import (
    ConversionResult,
    DivergentMetadata,
    IngestionReport,
    SourceMetadata,
    roman_to_int,
)

Json = Mapping[str, Any]

LEVELS: dict[str, ProvisionLevel] = {
    "artigo": ProvisionLevel.ARTICLE,
    "paragrafo": ProvisionLevel.PARAGRAPH,
    "inciso": ProvisionLevel.CLAUSE,
    "alinea": ProvisionLevel.SUBCLAUSE,
    "item": ProvisionLevel.ITEM,
}
CAPUT = "caput"
# Block with the text of another norm that the provision amends ("passa a vigorar com...").
AMENDMENT_BLOCK = "bloco.de.alteracao"
ARTICULATED = "componente.autonomo.articulado"
OMISSIS = "omissis"

NORM_TYPES: dict[str, StatuteType] = {
    "constituicao": StatuteType.CONSTITUTION,
    "lei": StatuteType.LAW,
    "lei.complementar": StatuteType.COMPLEMENTARY_LAW,
    "decreto.lei": StatuteType.DECREE_LAW,
}

# Version types of the source.
JUDICIAL = "Court_Decision_Version"
REPEAL = "Repeal_Version"
SUPPRESSION = "Suppression_Version"
VETOED_INSERTION = "Vetoed_Insertion_Version"
ORIGINAL = "Original_Version"
RENUMBERING = "Renumbering_Version"
RESTORATION = "Text_Restoration_Version"
RECTIFICATION = "Text_Rectification_Version"
REJECTED_VETO = "Rejected_Veto_Version"
SUPPRESSION_BY_MOVE = "Suppression_By_Moviment_Version"
INSERTION_BY_MOVE = "Insertion_By_Moviment_Version"
# RN-107: wording given or insertion by another norm.
AMENDMENTS = {
    "Insertion_Version",
    "Text_Change_Version",
    "Reinsertion_Version",
    "Text_Indirect_Change_Version",
}
# Versions that neither give nor take wording: skipped in the history (RN-107).
NO_WORDING = {
    RENUMBERING,
    "Vetoed_Text_Change_Version",
    "Applicability_Suppression_Version",
    INSERTION_BY_MOVE,
}
KNOWN_TYPES = (
    AMENDMENTS
    | NO_WORDING
    | {
        ORIGINAL,
        JUDICIAL,
        REPEAL,
        SUPPRESSION,
        VETOED_INSERTION,
        RESTORATION,
        RECTIFICATION,
        REJECTED_VETO,
        SUPPRESSION_BY_MOVE,
    }
)

# RN-106: markers in the official text.
REPEALED_TEXT_MARK = re.compile(r"^\(\s*revogad[oa]\b", re.IGNORECASE)
SUPPRESSED_TEXT_MARK = re.compile(r"^\(\s*suprimid[oa]\b", re.IGNORECASE)
VETOED_TEXT_MARK = re.compile(r"^\(\s*vetad[oa]\s*\)", re.IGNORECASE)

_URN = re.compile(r"(urn:lex:[^@!&\s]+)")
_URN_DATE = re.compile(r"urn:lex:br:[^;@]*?:(\d{4}-\d{2}-\d{2});")
_NAME_DATE = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
# RN-107 v1.3: rectified norm and vetoed law, read from the name the source gives the version.
_RECTIFIED = re.compile(r"^Retifica[çc][ãa]o (?:à|ao|a|da|do) (.+? de \d{2}/\d{2}/\d{4})")
_VETOED = re.compile(r"\bVeto(?: \w+)* Rejeitado d[ao] (.+? de \d{2}/\d{2}/\d{4})")


class _Refusal(Exception):
    """A case the adapter does not settle on its own; it becomes an error in the report."""

    def __init__(self, reason: str, source_id: str | None = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.source_id = source_id


# --- Metadata (RN-103) ----------------------------------------------------------------------


def _last_segment(type: Any) -> str:
    type_id = type.get("@id", "") if isinstance(type, Mapping) else str(type or "")
    return str(type_id).rsplit(":", 1)[-1]


def extract_metadata(raw: Json) -> SourceMetadata:
    """RN-103: URN, type, number and date come from the source, never from the catalog.

    The source marks `legislationLegalForce = NotInForce` at the top of repealed statutes and
    leaves the field out in those in force; the `repealed` check depends on that convention.
    """
    urn = str(raw["legislationIdentifier"])
    type = NORM_TYPES.get(_last_segment(raw.get("legislationType")))
    m = re.search(r";(\d+)$", urn.split("@")[0].split("!")[0])
    number = int(m.group(1)) if m and type is not StatuteType.CONSTITUTION else None
    return SourceMetadata(
        urn=urn,
        type=type,
        number=number,
        enacted_on=date.fromisoformat(str(raw["legislationDate"])),
        repealed=raw.get("legislationLegalForce") == "NotInForce",
        name=str(raw.get("headline") or raw.get("name") or ""),
    )


def check_metadata(meta: SourceMetadata, entry: CatalogEntry) -> None:
    """RN-103: type, number, date and status must match the catalog (RN-101/RN-102)."""
    differences = [
        f"{field_name}: catálogo={expected!r}, fonte={actual!r}"
        for field_name, expected, actual in (
            ("tipo", entry.type, meta.type),
            ("numero", entry.number, meta.number),
            ("data", entry.enacted_on, meta.enacted_on),
            ("revogado", entry.repealed, meta.repealed),
        )
        if expected != actual
    ]
    if differences:
        raise DivergentMetadata(f"{entry.id}: " + "; ".join(differences))


# --- Versions ------------------------------------------------------------------------------


def _as_list(x: Any) -> list[Any]:
    return x if isinstance(x, list) else ([] if x is None else [x])


def _tokens(version: Json) -> set[str]:
    return {t.strip() for t in str(version.get("legislationType", "")).split(",")}


def _source_id(node: Json) -> str:
    return str(node.get("legislationIdentifier", "")).split("!")[-1]


@dataclass(frozen=True, slots=True)
class _Versions:
    """Legislative versions of a node and the index of the effective one (RN-106, RN-108)."""

    legislative: list[Json]
    index: int

    @property
    def effective(self) -> Json:
        return self.legislative[self.index]


def _versions(node: Json) -> _Versions:
    """Ignores versions by court decision (RN-106) and picks the one in force.

    If the one in force in the source is a court decision, the last legislative one prevails.
    Any other situation (no legislative version, more than one in force, none in force without a
    court decision) is refused.
    """
    all_versions = _as_list(node.get("workExample"))
    unknown = sorted({t for v in all_versions for t in _tokens(v)} - KNOWN_TYPES)
    if unknown:
        raise _Refusal(f"tipo de versão desconhecido: {unknown}")
    legislative = [v for v in all_versions if JUDICIAL not in _tokens(v)]
    if not legislative:
        raise _Refusal("só há versões por decisão judicial")
    in_force_ids = [
        i for i, v in enumerate(legislative) if v.get("legislationLegalForce") != "NotInForce"
    ]
    if len(in_force_ids) > 1:
        raise _Refusal("mais de uma versão vigente na fonte")
    if in_force_ids:
        return _Versions(legislative, in_force_ids[0])
    if len(legislative) == len(all_versions):
        raise _Refusal("nenhuma versão vigente na fonte")
    return _Versions(legislative, len(legislative) - 1)


def _norm(version: Json) -> str | None:
    """The norm that produced the version: the name the source gives or, without a name, its URN."""
    consolidates = version.get("legislationConsolidates")
    if not isinstance(consolidates, Mapping):
        return None
    if consolidates.get("name"):
        return str(consolidates["name"]).strip()
    m = _URN.search(str(consolidates.get("@id", "")))
    return m.group(1) if m else None


def _from_provisional_measure(version: Json) -> bool:
    """A version produced by a provisional measure (by the norm's name or URN)."""
    consolidates = version.get("legislationConsolidates")
    if not isinstance(consolidates, Mapping):
        return False
    return str(consolidates.get("name", "")).startswith("Medida Provisória") or (
        ":medida.provisoria:" in str(consolidates.get("@id", ""))
    )


def _norm_date(version: Json) -> date | None:
    """RN-107: date of the amending norm, taken from the URN or the name the source has."""
    consolidates = version.get("legislationConsolidates")
    if not isinstance(consolidates, Mapping):
        return None
    m = _URN_DATE.search(str(consolidates.get("@id", "")))
    if m:
        return date.fromisoformat(m.group(1))
    m = _NAME_DATE.search(str(consolidates.get("name", "")))
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


@dataclass(frozen=True, slots=True)
class _Amendment:
    norm: str | None
    norm_date: date | None
    found: bool  # there was a wording given/insertion, even without norm or date in the source


_NO_AMENDMENT = _Amendment(None, None, found=False)


def _amendment(v: _Versions, statute_date: date) -> _Amendment:
    """RN-107: the norm that gave the wording in force, and its date.

    Only for a provision in force. Walks back from the effective version. Renumbering, veto of an
    amendment, suppression of applicability and move give no wording and are skipped; a
    rectification counts by the rectified norm and a rejected veto by the vetoed law (v1.3). A
    restored wording counts by the norm that gave it: the version before the MP versions that the
    restoration undoes, which must have the same text; if it is the original, it stays empty. Any
    other case is refused.
    """
    if _status(v.effective).status is not ProvisionStatus.IN_FORCE:
        return _NO_AMENDMENT
    i = v.index
    while i >= 0:
        version = v.legislative[i]
        tokens = _tokens(version)
        if RESTORATION in tokens:
            # Undoes the MP versions right before it; the version before them prevails.
            j = i
            while j > 0 and _from_provisional_measure(v.legislative[j - 1]):
                j -= 1
            if j == i or j == 0 or v.legislative[j - 1].get("text") != version.get("text"):
                raise _Refusal("redação restaurada sem MP desfeita ou sem a redação anterior")
            i = j - 1
            continue
        if RECTIFICATION in tokens:
            return _cited_norm(version, _RECTIFIED, "norma retificada", statute_date)
        if REJECTED_VETO in tokens:
            return _cited_norm(version, _VETOED, "lei vetada", statute_date)
        if tokens & AMENDMENTS:
            norm = _norm(version)
            return _Amendment(norm, _norm_date(version) if norm else None, found=True)
        if ORIGINAL in tokens:
            return _NO_AMENDMENT
        if not tokens <= NO_WORDING:
            raise _Refusal(f"versão {sorted(tokens)} no histórico da redação vigente")
        i -= 1
    return _NO_AMENDMENT


def _cited_norm(
    version: Json, pattern: re.Pattern[str], what: str, statute_date: date
) -> _Amendment:
    """RN-107 v1.3: the norm comes from the version's name (e.g. "Retificação à <norma> de
    dd/mm/aaaa").

    If the norm is the statute itself (same date), RN-107 does not define the result: refused.
    """
    name = str((version.get("legislationConsolidates") or {}).get("name") or "")
    m = pattern.search(name)
    if not m:
        raise _Refusal(f"{what} não identificada na fonte ({name!r})")
    norm = m.group(1).strip()
    d = _NAME_DATE.search(norm)
    assert d  # guaranteed by the pattern
    norm_date = date(int(d.group(3)), int(d.group(2)), int(d.group(1)))
    if norm_date == statute_date:
        raise _Refusal(f"{what} é o próprio diploma ({norm!r}): caso não definido na RN-107")
    return _Amendment(norm, norm_date, True)


def _most_recent(amendments: list[_Amendment]) -> _Amendment:
    """RN-107: with more than one, the most recent prevails; if that cannot be known, refused."""
    with_norm = {a.norm: a for a in amendments if a.norm}
    without_norm = [a for a in amendments if a.found and not a.norm]
    if without_norm and len(with_norm) + len(without_norm) > 1:
        raise _Refusal("alteração sem norma junto de outra: não dá para saber a mais recente")
    if len(with_norm) > 1:
        if any(a.norm_date is None for a in with_norm.values()):
            raise _Refusal("alterações sem data: não dá para saber a mais recente (RN-107)")
        return max(with_norm.values(), key=lambda a: a.norm_date or date.min)
    if with_norm:
        return next(iter(with_norm.values()))
    found_amendments = [a for a in amendments if a.found]
    return found_amendments[0] if found_amendments else _NO_AMENDMENT


@dataclass(frozen=True, slots=True)
class _Status:
    status: ProvisionStatus
    repealed_by: str | None = None
    suppression: bool = False


def _status(version: Json) -> _Status:
    """RN-106: status from the effective version and the markers in the official text."""
    tokens = _tokens(version)
    text = str(version.get("text") or "").strip()
    if REPEAL in tokens or REPEALED_TEXT_MARK.match(text):
        return _Status(ProvisionStatus.REPEALED, _norm(version))
    if SUPPRESSION in tokens or SUPPRESSED_TEXT_MARK.match(text):
        return _Status(ProvisionStatus.REPEALED, _norm(version), suppression=True)
    if VETOED_INSERTION in tokens or VETOED_TEXT_MARK.match(text):
        return _Status(ProvisionStatus.VETOED)
    return _Status(ProvisionStatus.IN_FORCE)


def _article_status(of_article: _Status, of_caput: _Status) -> tuple[_Status, bool]:
    """RN-106 with caput ≡ article: the status of the caput in force always prevails.

    Decision of 01/12/2026: when the article's node and the caput's node differ in the source
    (e.g. article marked as repealed and caput reinserted), the caput prevails. Also returns
    whether they differed, for the report.
    """
    return of_caput, of_article.status is not ProvisionStatus.IN_FORCE and (
        of_article.status is not of_caput.status
    )


# --- Text and labels (RN-303) ---------------------------------------------------------------


def clean_text(text: str) -> str:
    """Strips embedded markup (e.g. a <span> with a cross-reference) and normalizes spaces."""
    without_tags = re.sub(r"<[^>]+>", "", text)
    return re.sub(r"\s+", " ", html.unescape(without_tags)).strip()


def _suffix(letter: str | None) -> str:
    return letter.upper() if letter else ""


def segment_from_label(level: ProvisionLevel, label: str) -> str | None:
    """RN-303 and RN-302: segment of the canonical ID from the source label."""
    r = label.strip()
    if level is ProvisionLevel.ARTICLE:
        m = re.match(r"^Art\.?\s*(\d{1,3}(?:\.\d{3})*|\d+)\s*[ºo°]?\s*(?:-\s*([A-Z]{1,2}))?\b", r)
        return f"art{int(m.group(1).replace('.', ''))}{_suffix(m.group(2))}" if m else None
    if level is ProvisionLevel.PARAGRAPH:
        if re.match(r"^Par[áa]grafo\s+[úu]nico", r, re.IGNORECASE):
            return "parunico"
        m = re.match(r"^§\s*(\d+)\s*[ºo°]?\s*(?:-\s*([A-Z]{1,2}))?", r)
        return f"par{int(m.group(1))}{_suffix(m.group(2))}" if m else None
    if level is ProvisionLevel.CLAUSE:
        m = re.match(r"^([IVXLCDM]+)\s*(?:-\s*([A-Z]{1,2}))?\s*[–—-]?\s*$", r)
        n = roman_to_int(m.group(1)) if m else None
        return f"inc{n}{_suffix(m.group(2))}" if m and n else None
    if level is ProvisionLevel.SUBCLAUSE:
        m = re.match(r"^([a-z])\s*(?:-\s*([A-Z]{1,2}))?\s*\)", r)
        return f"ali{m.group(1)}{_suffix(m.group(2))}" if m else None
    m = re.match(r"^(\d+)\s*(?:-\s*([A-Z]{1,2}))?\s*[.)–—-]?\s*$", r)
    return f"item{int(m.group(1))}{_suffix(m.group(2))}" if m else None


def segment_from_source_id(level: ProvisionLevel, source_id: str) -> str | None:
    """The equivalent segment, read from the last part of the source identifier."""
    last = source_id.split(",")[0].split("_")[-1]
    m = re.match(r"^(art|par|inc|ali|ite|item)(\d+)(u)?(?:-(\d+))?$", last)
    if not m:
        return None
    prefix, n, sole, addition = m.groups()
    letter = chr(ord("A") + int(addition) - 1) if addition else ""
    if level is ProvisionLevel.ARTICLE and prefix == "art":
        return f"art{n}{letter}"
    if level is ProvisionLevel.PARAGRAPH and prefix == "par":
        return "parunico" if sole else f"par{n}{letter}"
    if level is ProvisionLevel.CLAUSE and prefix == "inc":
        return f"inc{n}{letter}"
    if level is ProvisionLevel.SUBCLAUSE and prefix == "ali":
        return f"ali{chr(ord('a') + int(n) - 1)}{letter}"
    if level is ProvisionLevel.ITEM and prefix in {"ite", "item"}:
        return f"item{n}{letter}"
    return None


def _segment(level: ProvisionLevel, source_id: str, v: _Versions) -> tuple[str, str, bool]:
    """RN-303: (segment, label, label missing). The label in force decides; a difference from the
    source identifier is accepted only when the source records a renumbering."""
    source_segment = segment_from_source_id(level, source_id)
    label = str(v.effective.get("name") or "").strip()
    missing = not label
    if missing:
        previous = [str(x["name"]).strip() for x in v.legislative[: v.index] if x.get("name")]
        label = previous[-1] if previous else ""
    segment = segment_from_label(level, label) if label else source_segment
    if segment is None:
        raise _Refusal(f"rótulo não reconhecido ({label!r})")
    renumbered = any(RENUMBERING in _tokens(x) for x in v.legislative[: v.index + 1])
    if segment != source_segment and (missing or not renumbered):
        raise _Refusal(f"rótulo {label!r} não corresponde ao identificador da fonte")
    return segment, label or segment, missing


# --- Tree walk -------------------------------------------------------------------------------


def _children(node: Json) -> list[Json]:
    return [f for f in _as_list(node.get("hasPart")) if isinstance(f, Mapping)]


def _node_type(node: Json) -> str:
    return _last_segment(node.get("legislationType"))


def _descendants(node: Json) -> Iterator[Json]:
    for child in _children(node):
        yield child
        yield from _descendants(child)


def _mp_suppressed(node: Json) -> bool:
    """Node of a lapsed or converted MP: MP identifier and an effective suppression version."""
    if ",mpv-" not in _source_id(node):
        return False
    try:
        return SUPPRESSION in _tokens(_versions(node).effective)
    except _Refusal:
        return False


def _moved(node: Json) -> bool:
    """RN-106 v1.3: old position of a moved provision (effective movement version)."""
    try:
        return SUPPRESSION_BY_MOVE in _tokens(_versions(node).effective)
    except _Refusal:
        return False


def _key(source_id: str) -> str:
    """The identifier without the norm suffixes (",mpv-…", ",lei-…", ",emc-…") of each part."""
    return re.sub(r",[^_]*", "", source_id)


def _text(version: Json) -> str:
    return clean_text(str(version.get("text") or ""))


class _TreeConverter:
    def __init__(self, entry: CatalogEntry, root: Json) -> None:
        statute_id = entry.id
        self.statute_id = statute_id
        self.statute_date = entry.enacted_on
        self.report = IngestionReport(statute_id=statute_id)
        self.provisions: list[Provision] = []
        self.blocks: list[AmendmentBlock] = []
        self._ids: set[str] = set()
        self._by_key: dict[str, list[Json]] = {}
        for node in _descendants(root):
            self._by_key.setdefault(_key(_source_id(node)), []).append(node)

    def _history(self, node: Json) -> _Versions:
        """The node's versions; for a moved node, preceded by those of its old position (v1.3)."""
        v = _versions(node)
        if INSERTION_BY_MOVE not in _tokens(v.legislative[0]):
            return v
        origins = [
            n for n in self._by_key.get(_key(_source_id(node)), []) if n is not node and _moved(n)
        ]
        if len(origins) != 1:
            raise _Refusal(f"deslocamento sem posição anterior única ({len(origins)} candidatas)")
        vo = _versions(origins[0])
        previous = vo.legislative[: vo.index]
        if vo.index != len(vo.legislative) - 1 or not previous:
            raise _Refusal("posição anterior do deslocamento sem histórico")
        if _text(previous[-1]) != _text(v.legislative[0]):
            raise _Refusal("texto deslocado difere do texto na posição anterior")
        return _Versions([*previous, *v.legislative], v.index + len(previous))

    def _exclude_moved(self, node: Json) -> None:
        """RN-106 v1.3: the old position leaves the base; its descendants must have left too."""
        intruders = [_source_id(d) for d in _descendants(node) if not _moved(d)]
        if intruders:
            raise _Refusal(f"posição deslocada com descendentes não deslocados: {intruders}")
        for old_node in [node, *_descendants(node)]:
            new_nodes = [
                n
                for n in self._by_key.get(_key(_source_id(old_node)), [])
                if n is not old_node
                and any(INSERTION_BY_MOVE in _tokens(x) for x in _as_list(n.get("workExample"))[:1])
            ]
            if len(new_nodes) != 1:
                raise _Refusal(
                    "posição deslocada sem posição nova única "
                    f"({_source_id(old_node)}: {len(new_nodes)})"
                )
        self.report.moved.append(_source_id(node))
        self.report.moved.extend(
            _source_id(d) for d in _descendants(node) if _node_type(d) in LEVELS
        )

    def _mp_repeated(self, node: Json) -> bool:
        """RN-106 v1.3: an MP node in force repeated by the conversion law with the same text.

        Without another node in force at the same position, the MP stays (MP in force). With
        another node of different text, or with descendants, refused.
        """
        others = []
        for n in self._by_key.get(_key(_source_id(node)), []):
            if n is node or ",mpv-" in _source_id(n) or _node_type(n) != _node_type(node):
                continue
            try:
                vn = _versions(n)
            except _Refusal:
                continue
            if _status(vn.effective).status is ProvisionStatus.IN_FORCE:
                others.append(vn)
        if not others:
            return False
        mp_text = _text(_versions(node).effective)
        equal = [vn for vn in others if _text(vn.effective) == mp_text]
        if not equal:
            raise _Refusal("nó de MP vigente repetido por outro nó com texto diferente")
        if len(equal) > 1:
            raise _Refusal("nó de MP vigente repetido por mais de um nó com o mesmo texto")
        if any(_node_type(d) in LEVELS for d in _descendants(node)):
            raise _Refusal("nó de MP vigente repetido pela lei, mas com descendentes")
        self.report.mp_repeated_by_law.append(_source_id(node))
        return True

    def walk(self, node: Json, parent_id: str | None) -> None:
        type = _node_type(node)
        if type == AMENDMENT_BLOCK:
            try:
                self._store_block(node, parent_id)
            except _Refusal as e:
                self.report.errors.append(f"{e.source_id or _source_id(node)}: {e.reason}")
            return
        if type in LEVELS:
            try:
                self._provision(node, LEVELS[type], parent_id)
            except _Refusal as e:
                self.report.errors.append(f"{e.source_id or _source_id(node)}: {e.reason}")
            return
        for child in _children(node):
            self.walk(child, parent_id)

    def _store_block(self, node: Json, parent_id: str | None) -> None:
        """RN-105 v1.4: the content is another norm's; it stays out of the base, kept apart."""
        if parent_id is None:
            raise _Refusal("bloco de alteração fora de dispositivo")
        texts = []
        for d in _descendants(node):
            if _node_type(d) == OMISSIS:
                continue  # dotted line: marks a part not reproduced, without text
            if _node_type(d) not in LEVELS and _node_type(d) != CAPUT:
                raise _Refusal(
                    f"tipo de nó {_node_type(d)!r} dentro de bloco de alteração", _source_id(d)
                )
            try:
                text = _text(_versions(d).effective)
            except _Refusal as e:
                raise _Refusal(e.reason, _source_id(d)) from e
            if text:
                texts.append(text)
        if not texts:
            raise _Refusal("bloco de alteração sem texto")
        self.report.in_amendment_blocks.extend(
            _source_id(d) for d in _descendants(node) if _node_type(d) in LEVELS
        )
        self.blocks.append(
            AmendmentBlock(self.statute_id, parent_id, _source_id(node), " ".join(texts))
        )

    def _count_judicial(self, node: Json) -> None:
        self.report.ignored_judicial_versions += sum(
            1 for v in _as_list(node.get("workExample")) if JUDICIAL in _tokens(v)
        )

    def _exclude_mp(self, node: Json) -> None:
        """Excludes the MP node and its subtree if every descendant is a suppressed MP too."""
        intruders = [_source_id(d) for d in _descendants(node) if not _mp_suppressed(d)]
        if intruders:
            raise _Refusal(f"nó de MP suprimido com descendentes não suprimidos: {intruders}")
        self.report.excluded_mp.append(_source_id(node))
        self.report.excluded_mp.extend(
            _source_id(d) for d in _descendants(node) if _node_type(d) in LEVELS
        )

    def _provision(self, node: Json, level: ProvisionLevel, parent_id: str | None) -> None:
        source_id = _source_id(node)
        self._count_judicial(node)
        if _mp_suppressed(node):
            self._exclude_mp(node)
            return
        if _moved(node):
            self._exclude_moved(node)
            return
        if ",mpv-" in source_id and self._mp_repeated(node):
            return

        v = self._history(node)
        children = _children(node)
        caput = next((f for f in children if _node_type(f) == CAPUT), None)
        status = _status(v.effective)
        conflict = False
        amendments = [_amendment(v, self.statute_date)]
        text = str(v.effective.get("text") or "")
        notes = [v.effective.get("publisherNote")]
        if caput is not None:
            self._count_judicial(caput)
            try:
                vc = self._history(caput)
                amendments.append(_amendment(vc, self.statute_date))
            except _Refusal as e:
                raise _Refusal(e.reason, _source_id(caput)) from e
            status, conflict = _article_status(status, _status(vc.effective))
            text = str(vc.effective.get("text") or "")
            notes.append(vc.effective.get("publisherNote"))
            if conflict:
                # RN-106 v1.2: in a conflict, the caput's text, norm and annotations prevail.
                amendments, notes = amendments[1:], notes[1:]

        segment, label, missing = _segment(level, source_id, v)
        if missing:
            self.report.missing_labels.append(source_id)
        new_id = f"{parent_id}.{segment}" if parent_id else f"{self.statute_id}:{segment}"
        if new_id in self._ids:
            raise _Refusal(f"ID canônico repetido ({new_id})")

        in_force = status.status is ProvisionStatus.IN_FORCE
        amendment = _most_recent(amendments) if in_force else _NO_AMENDMENT
        if status.suppression:
            self.report.suppressions_outside_mp.append(source_id)
        if conflict:
            self.report.article_caput_conflicts.append(new_id)
        if amendment.found and amendment.norm_date is None:
            self.report.no_amendment_date.append(new_id)

        self._ids.add(new_id)
        self.provisions.append(
            Provision(
                id=new_id,
                statute_id=self.statute_id,
                parent_id=parent_id,
                order=len(self.provisions) + 1,
                label=label,
                text=clean_text(text),
                status=status.status,
                repealed_by=status.repealed_by,
                amended_by=amendment.norm,
                last_amended_on=amendment.norm_date,
                level=level,
                source_id=source_id,
                annotations=tuple(dict.fromkeys(clean_text(str(n)) for n in notes if n)),
            )
        )
        grandchildren = _children(caput) if caput is not None else []
        for child in [*grandchildren, *(f for f in children if f is not caput)]:
            self.walk(child, new_id)

    def finish(self) -> IngestionReport:
        r = self.report
        r.total_provisions = len(self.provisions)
        r.by_level = dict(sorted(Counter(d.level.value for d in self.provisions).items()))
        r.by_status = dict(sorted(Counter(d.status.value for d in self.provisions).items()))
        in_force_ids = [d.id for d in self.provisions if d.status is ProvisionStatus.IN_FORCE]
        r.repealed_with_children_in_force = [
            d.id
            for d in self.provisions
            if d.status is not ProvisionStatus.IN_FORCE
            and any(i.startswith(d.id + ".") for i in in_force_ids)
        ]
        return r


def convert_tree(raw: Json, entry: CatalogEntry) -> ConversionResult:
    """Converts the source tree into provisions of the base (RN-105 to RN-108, RN-303)."""
    tree_converter = _TreeConverter(entry, raw)
    articulados = [n for n in _descendants(raw) if _node_type(n) == ARTICULATED]
    if len(articulados) > 1:
        # E.g. the ADCT as a second set of articles in the CF (out of scope, section 13).
        tree_converter.report.errors.append(
            f"{_source_id(raw)}: {len(articulados)} articulados na fonte; só um é previsto"
        )
    for node in _children(raw):
        tree_converter.walk(node, None)
    return ConversionResult(
        extract_metadata(raw),
        tree_converter.provisions,
        tree_converter.finish(),
        tree_converter.blocks,
    )
