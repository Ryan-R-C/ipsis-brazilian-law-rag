"""From the nodes read on the page to the provisions of the base: status (RN-106), last
amendment (RN-107) and the gaps in the sequence (RN-105)."""

import re
from dataclasses import dataclass
from datetime import date

from ipsis.domain import Dispositivo, NivelDispositivo, StatusDispositivo
from ipsis.ingestion.common import RelatorioIngestao
from ipsis.ingestion.planalto_html.annotations import (
    REPEALED_MARK,
    VETOED_MARK,
    Anotacao,
    DatasLexml,
    annotation_kind,
    norm_with_date,
    norma_para_lexml,
)
from ipsis.ingestion.planalto_html.page import limpar
from ipsis.ingestion.planalto_html.tables import RESTAURACOES

# Text of a vetoed or repealed provision that the page leaves empty.
_EMPTY_MARK = {StatusDispositivo.VETADO: "(VETADO)", StatusDispositivo.REVOGADO: "(Revogado)"}


@dataclass
class Node:
    """A provision while the page is read (mutable until the end of the reading)."""

    id: str
    level: NivelDispositivo
    parent_id: str | None
    label: str
    texts: list[str]
    annotations: list[Anotacao]
    source_id: str
    order: tuple[int, str]
    removed: bool = False


class Refusal(Exception):
    """The source has a case the RN do not define: an error in the report, never a guess."""


class _Original:
    """Marker: the restored wording is the statute's original (RN-107: empty fields)."""


_ORIGINAL = _Original()


class ProvisionBuilder:
    """Builds the `Dispositivo` of each node; refusals go to the report as errors."""

    def __init__(
        self, statute_id: str, report: RelatorioIngestao, lexml_dates: DatasLexml | None
    ) -> None:
        self.statute_id = statute_id
        self.report = report
        self.lexml_dates = lexml_dates

    def build_all(self, sequence: list[Node]) -> list[Dispositivo]:
        out: list[Dispositivo] = []
        for node in sequence:
            if node.removed:
                continue
            try:
                out.append(self._build(node, len(out) + 1))
            except Refusal as r:
                self.report.erros.append(f"{node.source_id} ({node.id}): {r}")
        return out

    def _build(self, node: Node, order: int) -> Dispositivo:
        text = limpar(" ".join(node.texts))
        if re.fullmatch(r"[\s.;,:]*", text):
            text = ""  # "Art. 43. (Revogado pela …)." leaves only the period
        repeals = [a for a in node.annotations if annotation_kind(a) == "revogacao"]
        amendments = [a for a in node.annotations if annotation_kind(a) == "alteracao"]
        status = _status(text, repeals)
        if any(annotation_kind(a) == "retificacao" for a in node.annotations):
            raise Refusal("redação corrigida por retificação do próprio diploma (RN-107)")
        restorations = [a for a in node.annotations if annotation_kind(a) == "restauracao"]
        restored: tuple[str, date] | _Original | None = None
        if status is StatusDispositivo.VIGENTE and restorations:
            restored = self._restoration(node.id, restorations, amendments)
        if not text and status is StatusDispositivo.VIGENTE:
            # The page only has the label (e.g. "§ 1º (Vide ADIN …)"): the provision exists, but
            # the source does not have its text. A court decision changes neither text nor
            # status (RN-106).
            self.report.vigentes_sem_texto.append(node.id)
        repealed_by = _repealed_by(text, status, repeals, amendments)
        amended_by, amendment_date = self._amended_by(node, status, restored, amendments)
        return Dispositivo(
            id=node.id,
            diploma_id=self.statute_id,
            pai_id=node.parent_id,
            ordem=order,
            rotulo=node.label,
            texto=text or _EMPTY_MARK.get(status, ""),
            status=status,
            revogado_por=repealed_by,
            alterado_por=amended_by,
            data_ultima_alteracao=amendment_date,
            nivel=node.level,
            id_fonte=node.source_id,
            anotacoes=tuple(dict.fromkeys(a.texto for a in node.annotations)),
        )

    def _amended_by(
        self,
        node: Node,
        status: StatusDispositivo,
        restored: "tuple[str, date] | _Original | None",
        amendments: list[Anotacao],
    ) -> tuple[str | None, date | None]:
        """RN-107: norm and date of the last amendment (empty for the original wording)."""
        if isinstance(restored, _Original):
            self.report.redacao_original_restaurada += 1
            return None, None
        if restored is not None:
            return restored
        if status is not StatusDispositivo.VIGENTE or not amendments:
            return None, None
        chosen = _latest(amendments)
        amended_by, amendment_date = norm_with_date(chosen), chosen.data
        if amendment_date is None:
            amendment_date = self._lexml_date(amended_by)
        if amendment_date is None:
            self.report.sem_data_alteracao.append(node.id)
        return amended_by, amendment_date

    def _lexml_date(self, norm: str) -> date | None:
        """RN-107: without the full date in the source, it is looked up in the LexML metadata.
        It only counts with type, number and year checked in the title (see
        `ipsis.base.lexml.data_no_titulo`)."""
        key = norma_para_lexml(norm)
        if self.lexml_dates is None or key is None:
            return None
        found = self.lexml_dates(*key)
        if found is None or found.year != key[2]:
            return None
        self.report.datas_pelo_lexml[norm] = found.isoformat()
        return found

    def _restoration(
        self, id_: str, restorations: list[Anotacao], amendments: list[Anotacao]
    ) -> "tuple[str, date] | _Original | None":
        """RN-107 with the closed table `RESTAURACOES`: the restored wording is the one prior to
        the suspended norm. An amendment after the restoration still counts (returns None, and
        the common path picks the latest)."""
        rules = RESTAURACOES.get(self.statute_id, ())
        years: list[int] = []
        result: tuple[str, date] | _Original | None = None
        for a in restorations:
            rule = next((r for r in rules if r.anotacao.search(a.texto)), None)
            if rule is None:
                raise Refusal(
                    "redação restabelecida sem regra em RESTAURACOES: a página não diz que norma "
                    "deu a redação restaurada (RN-107)"
                )
            years.append(rule.ano)
            result = next(
                (
                    (norm, norm_date)
                    for prefix, (norm, norm_date) in rule.redacao_anterior.items()
                    if id_ == prefix or id_.startswith(prefix + ".")
                ),
                _ORIGINAL,
            )
        if amendments:
            if any(a.ano is None or a.ano <= max(years) for a in amendments):
                raise Refusal("alteração e restauração sem ordem certa entre elas (RN-107)")
            return None
        return result


def _status(text: str, repeals: list[Anotacao]) -> StatusDispositivo:
    """RN-106: vetoed or repealed by the mark in the text or by a repeal annotation."""
    if VETOED_MARK.match(text):
        return StatusDispositivo.VETADO
    if REPEALED_MARK.match(text) or repeals:
        return StatusDispositivo.REVOGADO
    return StatusDispositivo.VIGENTE


def _repealed_by(
    text: str, status: StatusDispositivo, repeals: list[Anotacao], amendments: list[Anotacao]
) -> str | None:
    """Norm that repealed the provision, as in the source."""
    if repeals:
        return norm_with_date(repeals[-1])
    if status is not StatusDispositivo.REVOGADO:
        return None
    m = re.search(r"\bpel[oa]s?\s+(.+?)\)?$", text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    if amendments:
        # "I - (revogado); (Redação dada pela Lei …)": the norm that gave the wording
        # "(revogado)".
        return norm_with_date(_latest(amendments))
    return None


def _latest(amendments: list[Anotacao]) -> Anotacao:
    """RN-107: the latest prevails; a tie in the year without a full date is not resolved."""
    norms = {norm_with_date(a): a for a in amendments}
    if len(norms) == 1:
        return next(iter(norms.values()))
    if any(a.ano is None for a in norms.values()):
        raise Refusal("alteração sem ano: não dá para saber a mais recente (RN-107)")
    latest_year = max(a.ano or 0 for a in norms.values())
    of_year = [a for a in norms.values() if a.ano == latest_year]
    if len(of_year) == 1:
        return of_year[0]
    if any(a.data is None for a in of_year):
        raise Refusal("alterações do mesmo ano sem data completa (RN-107)")
    return max(of_year, key=lambda a: a.data or date.min)


_CHILD_SEGMENT = re.compile(r"\.(par|inc|ali|item)(\d+|[a-z]|unico)$")


def sequence_gaps(provisions: list[Dispositivo]) -> list[str]:
    """Unsuffixed siblings missing from the sequence (§ 1º, § 3º without § 2º; a), c) without
    b)). A hole like this is a provision lost by the reading or absent from the source
    (RN-105)."""
    groups: dict[tuple[str, str], set[int]] = {}
    for d in provisions:
        m = _CHILD_SEGMENT.search(d.id)
        if m is None or d.pai_id is None:
            continue
        if m[2] == "unico":
            groups.setdefault((d.pai_id, "par"), set()).add(1)  # "Parágrafo único" and "§ 2º"
            continue
        v = m[2]
        groups.setdefault((d.pai_id, m[1]), set()).add(ord(v) - 96 if v.isalpha() else int(v))
    out: list[str] = []
    for (parent, seg), numbers in groups.items():
        for i in range(1, max(numbers)):
            # The alphabet of the time had no k, w and y: subclauses skip those letters.
            if i not in numbers and not (seg == "ali" and chr(i + 96) in "kwy"):
                out.append(f"{parent}.{seg}{chr(i + 96) if seg == 'ali' else i}")
    return out
