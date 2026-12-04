"""Conversion of the page lines into the nodes of the provisions, line by line.

Implementation rules (outside the RN, recorded in `docs/memoria/etapa-2b.md`):
- What comes before art. 1 and after the signature ("Brasília, …") is not a provision.
- A line that starts with "Pena" completes the text of the previous provision (it is part of it).
- A loose annotation line ("(Incluído pela …)") applies to the previous provision; after a
  hierarchy heading, it applies to the heading and is ignored.
- The other unlabeled lines (hierarchy headings, epigraphs, tables) do not go into the base and
  are counted in the report.
- Amendment block: lines that open with quotes up to the line that closes them (RN-105 v1.4).
- Articles out of order and labels the adapter does not recognize become errors in the report.
"""

import re
from collections import Counter
from dataclasses import dataclass, field

from ipsis.domain import BlocoAlteracao, NivelDispositivo, StatusDispositivo
from ipsis.ingestion.catalogo import EntradaCatalogo
from ipsis.ingestion.common import (
    MetadadosFonte,
    RelatorioIngestao,
    ResultadoConversao,
    romano_para_int,
)
from ipsis.ingestion.planalto_html.annotations import (
    REPEALED_MARK,
    SUSPECT_ANNOTATION,
    VETOED_MARK,
    Anotacao,
    DatasLexml,
    annotation_kind,
    ler_anotacoes,
)
from ipsis.ingestion.planalto_html.labels import (
    DOUBLE_SUFFIX,
    LOOKS_LIKE_LABEL,
    PARENTS,
    RANK,
    ROMAN_WITH_L,
    Rotulo,
    collective_labels,
    ler_rotulo,
)
from ipsis.ingestion.planalto_html.metadata import conferir_epigrafe
from ipsis.ingestion.planalto_html.page import Linha, decodificar, limpar, linhas_da_pagina
from ipsis.ingestion.planalto_html.provisions import Node, ProvisionBuilder, sequence_gaps
from ipsis.ingestion.planalto_html.tables import (
    CHECKED_OUT,
    CORRECOES_DE_ANOTACAO,
    CORRECOES_DE_ROTULO,
    SEM_ROTULO,
)

_OPENING_QUOTES = ('"', "“", "”", "'", "‘", "´´", "''")
_CLOSING_QUOTE = re.compile(r"[\"”“'’]\s*(?:\(\s*NR\s*\))?\s*[.;,]?\s*$", re.IGNORECASE)
_ANNEX = re.compile(r"ANEXOS?(?:\s+[IVX]+)?")
_SIGNATURE = re.compile(r"^(?:Rio de Janeiro|Bras[íi]lia|Petr[óo]polis)\s*,?\s*(?:em\s+)?\d", re.I)
# "Pena - reclusão …", "Pena Detenção …"; not "Pena de tentativa" (an epigraph of the CP). In the
# ECA, the "Medida Administrativa - …" of the administrative infractions has the same form.
_PENALTY = re.compile(
    r"^(?:Penas?|Medida\s+Administrativa)\s*"
    r"(?:[-–—:]|(?=(?i:\s+(?:reclus|deten|multa|pris|pagamento))))"
)
# Amendment without quotes only when the provision names the amended norm (e.g. ECA, art. 263).
_NAMED_NORM = re.compile(r"\b(?:Lei|Decreto|C[óo]digo|Consolida[çc][ãa]o)\b")
_TRIGGER = re.compile(
    r"(?:passa(?:m)?\s+a\s+vigorar|com\s+a\s+seguinte\s+reda[çc][ãa]o|seguintes?\s+altera"
    r"|acrescid[oa]s?\s+d[oa]s?\s+seguintes?|acrescente-se|acrescentad[oa]s?\s+d[oa]s?)"
    r"[^:]*:\s*$",
    re.IGNORECASE,
)
_HIERARCHY = re.compile(
    r"^(?:LIVRO|Livro|PARTE|Parte|T[ÍI]TULO|T[íi]tulo|CAP[ÍI]TULO|Cap[íi]tulo|SE[ÇC][ÃA]O|"
    r"Se[çc][ãa]o|SUBSE[ÇC][ÃA]O|Subse[çc][ãa]o)\b"
)
_ARTICLE_OR_PARAGRAPH = (NivelDispositivo.ARTIGO, NivelDispositivo.PARAGRAFO)


@dataclass
class _State:
    stack: list[Node] = field(default_factory=list)
    nodes: dict[str, Node] = field(default_factory=dict)
    sequence: list[Node] = field(default_factory=list)
    last: Node | None = None
    after_heading: bool = False
    block: list[str] | None = None
    block_owner: Node | None = None
    block_start: int = 0
    unquoted_block: list[str] = field(default_factory=list)
    trigger: Node | None = None  # provision announcing an amendment of another norm ("…:")
    unquoted_block_end: int | None = None  # number of the article that ends the unquoted block
    outside_rn303: bool = False  # inside a provision without an RN-303 ID, until the next article
    continuation: Node | None = None  # unlabeled lines that continue the text (SEM_ROTULO)
    table: Node | None = None  # table after the provision (SEM_ROTULO): stays out
    after_penalty: bool = False  # the previous line was a penalty: the next unlabeled is a heading
    # Penalty after a clause, put on the owner of the list: (owner, clause, text, annotations). If
    # a sibling of the clause follows, the list has a penalty per clause and it moves to the
    # clause (CP, art. 197).
    pending_penalty: tuple[Node, Node, str, list[Anotacao]] | None = None
    penalty_per_item: set[str] = field(default_factory=set)  # parents with a penalty per clause


class _Converter:
    def __init__(self, entry: EntradaCatalogo, repealed: bool) -> None:
        self.entry = entry
        self.statute_id = entry.id
        self.ignore_strike = repealed  # RN-102: the whole statute is struck through
        self.report = RelatorioIngestao(diploma_id=entry.id)
        self.state = _State()
        self.blocks: list[BlocoAlteracao] = []
        self.outside: Counter[str] = Counter()

    def _error(self, n: int, reason: str) -> None:
        self.report.erros.append(f"linha {n}: {reason}")

    def _text(self, line: Linha) -> str:
        """Text of the line, with the corrections of the closed tables (each one reported)."""
        text = line.completo if self.ignore_strike else line.vivo
        for wrong, right in CORRECOES_DE_ROTULO.get(self.statute_id, {}).items():
            if text.startswith(wrong):
                self.report.rotulos_corrigidos.append(f"{wrong!r} → {right!r}")
                return right + text[len(wrong) :]
        for wrong, right in CORRECOES_DE_ANOTACAO.get(self.statute_id, {}).items():
            if wrong in text:
                self.report.anotacoes_corrigidas.append(f"{wrong!r} → {right!r}")
                text = text.replace(wrong, right)
        if (m := ROMAN_WITH_L.match(text)) and romano_para_int(m[1].replace("l", "I")):
            right = m[1].replace("l", "I")
            self.report.rotulos_corrigidos.append(f"{m[1]!r} → {right!r}")
            return right + text[m.end() :]
        return text

    def convert(self, lines: list[Linha]) -> None:
        start = self._first_article(lines)
        if start is None:
            self.report.erros.append("art. 1º não encontrado na página")
            return
        self.outside["antes_do_art1"] = start
        for n in range(start, len(lines)):
            line = lines[n]
            if _SIGNATURE.match(line.completo) and self.state.block is None:
                self.outside["depois_da_assinatura"] = len(lines) - n
                break
            if _ANNEX.fullmatch(line.completo) and self.state.block is None:
                # Annex (e.g. the CLT table of activities): a table out of the base.
                self.outside["anexo_e_depois"] = len(lines) - n
                break
            self._line(n, line)
        if self.state.block is not None:
            self._error(self.state.block_start, "bloco de alteração sem aspas de fechamento")
        if self.state.unquoted_block_end is not None:
            self._error(self.state.block_start, "bloco de alteração sem aspas não terminou")

    def _first_article(self, lines: list[Linha]) -> int | None:
        start = 0
        if self.entry.planalto_inicio:
            # E.g. CLT: the decree-law that approves the Consolidation has its own arts. 1 and 2.
            mark = self.entry.planalto_inicio
            start = next((i for i, ln in enumerate(lines) if ln.completo == mark), len(lines))
        return next(
            (
                i
                for i in range(start, len(lines))
                if re.match(r"^Art\.?\s*1\s*[º°o.]", lines[i].completo)
            ),
            None,
        )

    # --- One line ------------------------------------------------------------------------------

    def _line(self, n: int, line: Linha) -> None:
        text = self._text(line)
        if self.state.block is not None:
            self._in_block(n, text)
            return
        if not text:
            self.outside["so_riscado"] += 1
            return
        if (
            self._in_unquoted_block(text)
            or self._starts_unquoted_block(n, text)
            or self._skips_double_suffix(text)
            or self._skips_outside_rn303(text)
            or self._skips_table(text)
            or self._starts_quoted_block(n, text)
            or self._reads_collective_label(n, text)
        ):
            return
        label = ler_rotulo(text)
        if label is None:
            self._unlabeled(n, text, line)
            return
        self._provision(n, label)

    def _in_unquoted_block(self, text: str) -> bool:
        """Inside an unquoted amendment block: the line belongs to it, until the next article of
        the statute (which closes the block and is read as usual)."""
        s = self.state
        if s.unquoted_block_end is None:
            return False
        label = ler_rotulo(text)
        ends = label is not None and label.nivel is NivelDispositivo.ARTIGO
        if not (ends and label is not None and label.ordem[0] >= s.unquoted_block_end):
            assert s.block_owner is not None
            s.unquoted_block.append(text)
            return True
        self._close_unquoted_block()
        return False

    def _starts_unquoted_block(self, n: int, text: str) -> bool:
        s = self.state
        if s.trigger is None:
            return False
        owner, s.trigger = s.trigger, None
        label = ler_rotulo(text)
        if (
            not text.startswith(_OPENING_QUOTES)
            and (label is None or label.nivel is not NivelDispositivo.ARTIGO)
            and _NAMED_NORM.search(" ".join(owner.texts))
        ):
            # Amendment without quotes (e.g. ECA, art. 263): it goes up to the next article of
            # the statute.
            article = owner.id.split(".")[0]
            s.block_owner, s.block_start = owner, n
            s.unquoted_block_end = s.nodes[article].order[0] + 1
            s.unquoted_block = [text]
            return True
        return False

    def _close_unquoted_block(self) -> None:
        s = self.state
        assert s.block_owner is not None
        content = limpar(" ".join(ler_anotacoes(t)[0] for t in s.unquoted_block))
        if not content:
            self._error(s.block_start, "bloco de alteração sem texto")
        else:
            self.blocks.append(
                BlocoAlteracao(self.statute_id, s.block_owner.id, f"linha{s.block_start}", content)
            )
            self.report.em_blocos_de_alteracao.append(f"linha{s.block_start}")
        s.block_owner, s.unquoted_block_end, s.unquoted_block = None, None, []

    def _skips_double_suffix(self, text: str) -> bool:
        """RN-303 has no ID for a double suffix: the provision and its children stay out."""
        s = self.state
        if not (m := DOUBLE_SUFFIX.match(text)):
            return False
        self.report.rotulos_fora_da_rn303.append(m.group(0).strip())
        s.outside_rn303, s.stack, s.last = True, [], None
        s.continuation = s.table = None
        self.outside["fora_da_rn303"] += 1
        return True

    def _skips_outside_rn303(self, text: str) -> bool:
        s = self.state
        if not s.outside_rn303:
            return False
        label = ler_rotulo(text)
        if label is None or label.nivel is not NivelDispositivo.ARTIGO:
            self.outside["fora_da_rn303"] += 1
            return True
        s.outside_rn303 = False
        return False

    def _skips_table(self, text: str) -> bool:
        s = self.state
        if s.table is None:
            return False
        # The table goes up to the next label of the owner's level or above ("a) Até …" inside
        # it is a table line, not a subclause).
        label = ler_rotulo(text)
        if label is None or RANK[label.nivel] > max(RANK[s.table.level], 1):
            self.outside["tabela"] += 1
            return True
        s.table = None
        return False

    def _starts_quoted_block(self, n: int, text: str) -> bool:
        s = self.state
        if not text.startswith(_OPENING_QUOTES):
            return False
        if s.last is None:
            self._error(n, "bloco de alteração fora de dispositivo")
            return True
        s.block, s.block_owner, s.block_start = [], s.last, n
        self._in_block(n, text)
        return True

    def _reads_collective_label(self, n: int, text: str) -> bool:
        if labels := collective_labels(text):
            for label in labels:
                self._provision(n, label)
            return True
        return False

    def _in_block(self, n: int, text: str) -> None:
        s = self.state
        assert s.block is not None and s.block_owner is not None
        without, _ = ler_anotacoes(text)
        if without:
            s.block.append(without)
        if _CLOSING_QUOTE.search(without or text):
            content = limpar(" ".join(s.block)).strip("\"“”'‘’ ")
            content = re.sub(r"\(\s*NR\s*\)\s*$", "", content).strip("\"“”'‘’ .")
            owner = s.block_owner
            if content:
                self.blocks.append(
                    BlocoAlteracao(self.statute_id, owner.id, f"linha{s.block_start}", content)
                )
                self.report.em_blocos_de_alteracao.append(f"linha{s.block_start}")
            s.block, s.block_owner = None, None

    # --- Unlabeled line ------------------------------------------------------------------------

    def _unlabeled(self, n: int, text: str, line: Linha) -> None:
        s = self.state
        # Penalty per clause only when the sibling comes right after the penalty (CP, art. 197);
        # with a heading in between (CP, art. 121, § 2º), the penalty belongs to the list owner.
        pending, s.pending_penalty = s.pending_penalty, None
        if self._struck_label_repealed(n, text, line):
            return
        rest, annotations = ler_anotacoes(text)
        if annotations and not rest:
            s.pending_penalty = pending
            self._loose_annotations(annotations)
            return
        if _PENALTY.match(text) and s.last is not None and not s.after_heading:
            self._penalty(n, rest, annotations)
            return
        if SUSPECT_ANNOTATION.search(rest):
            self._error(n, f"anotação não reconhecida: {text[:80]!r}")
            return
        if LOOKS_LIKE_LABEL.match(text):
            # A label the adapter does not read: skipping it would leave a provision out of the
            # base.
            self._error(n, f"rótulo não reconhecido: {text[:60]!r}")
            return
        if _HIERARCHY.match(text):
            s.after_heading = True
            self.outside["hierarquia"] += 1
            return
        if s.continuation is not None and not s.after_heading:
            self._continuation(rest, annotations)
            return
        # `_after_provision` returns False when the line is not the provision's own text: the
        # line then falls through, on purpose, to the epigraph count below.
        if (
            s.last
            and not s.after_heading
            and not s.after_penalty
            and self._after_provision(n, rest, annotations)
        ):
            return
        # Epigraph, name of a heading: not a provision, and a loose annotation that follows
        # applies to it.
        self.outside["sem_rotulo"] += 1
        s.after_heading = True

    def _struck_label_repealed(self, n: int, text: str, line: Linha) -> bool:
        """Old label and text struck through, live repeal mark: a repealed provision."""
        if (
            not self.ignore_strike
            and line.riscado
            and (label := ler_rotulo(line.riscado))
            and REPEALED_MARK.match(text)
        ):
            self._provision(n, Rotulo(label.nivel, label.segmento, label.ordem, label.rotulo, text))
            return True
        return False

    def _loose_annotations(self, annotations: list[Anotacao]) -> None:
        s = self.state
        if s.after_heading or s.last is None:
            self.outside["anotacao_de_titulo"] += 1
            return
        s.last.annotations.extend(annotations)

    def _penalty(self, n: int, rest: str, annotations: list[Anotacao]) -> None:
        """After a list, the penalty applies to the article or paragraph that contains it, not
        to the last item; if the list has a penalty per item, it applies to the item."""
        s = self.state
        assert s.last is not None
        s.after_penalty = True
        item = s.last
        if item.level in _ARTICLE_OR_PARAGRAPH or (
            item.parent_id in s.penalty_per_item and "".join(item.texts).endswith(":")
        ):
            item.texts.append(rest)
            item.annotations.extend(annotations)
            return
        owner = next((x for x in reversed(s.stack) if x.level in _ARTICLE_OR_PARAGRAPH), None)
        if owner is None:
            self._error(n, "pena sem artigo ou parágrafo")
            return
        if rest in owner.texts:
            # The same penalty repeated after added clauses (CP, art. 121, § 2º).
            owner.annotations.extend(annotations)
            return
        owner.texts.append(rest)
        owner.annotations.extend(annotations)
        s.pending_penalty = (owner, item, rest, annotations)

    def _continuation(self, rest: str, annotations: list[Anotacao]) -> None:
        s = self.state
        assert s.continuation is not None
        if re.search(r"[.;:,]$", rest):
            s.continuation.texts.append(rest)
            s.continuation.annotations.extend(annotations)
            return
        # Only a prose line (ending in punctuation) continues the text; a loose epigraph right
        # after a continuation (without a heading word) stays out, as an epigraph.
        s.continuation = None
        self.outside["sem_rotulo"] += 1
        s.after_heading = True

    def _after_provision(self, n: int, rest: str, annotations: list[Anotacao]) -> bool:
        """Unlabeled line right after a provision: continuation of the text, table, epigraph or
        note. Only the closed table `SEM_ROTULO` decides. After "…:", outside it, it becomes an
        error, so as not to truncate the text; after a period, it is an epigraph (returns False:
        counted as an unlabeled line)."""
        s = self.state
        assert s.last is not None
        treatment = SEM_ROTULO.get(self.statute_id, {}).get(s.last.id)
        if treatment in CHECKED_OUT:
            self.outside[CHECKED_OUT[treatment]] += 1
            s.after_heading = True  # what follows, up to the next label, stays out
            return True
        if treatment == "continuacao":
            s.continuation = s.last
            s.last.texts.append(rest)
            s.last.annotations.extend(annotations)
            return True
        if treatment == "tabela":
            s.table = s.last
            self.report.tabelas_fora.append(s.last.id)
            self.outside["tabela"] += 1
            return True
        colon = "".join(s.last.texts).endswith(":")
        if colon and treatment != "epigrafe":
            self._error(n, f"linha sem rótulo depois de {s.last.id} (termina em ':')")
            s.after_heading = True
            return True
        if colon:
            self.outside["epigrafe_apos_dois_pontos"] += 1
        return False

    # --- Labeled line --------------------------------------------------------------------------

    def _provision(self, n: int, label: Rotulo) -> None:
        s = self.state
        found, parent = self._parent(n, label)
        if not found:
            return
        parent_id = parent.id if parent else None
        canonical_id = (
            f"{parent_id}.{label.segmento}" if parent_id else f"{self.statute_id}:{label.segmento}"
        )
        siblings = [
            x
            for x in s.sequence
            if x.parent_id == parent_id and x.level is label.nivel and not x.removed
        ]
        previous = siblings[-1] if siblings else None
        if not self._check_sequence(n, label, canonical_id, siblings, previous):
            return

        renumbered, same_text = self._renumbered_sole_paragraph(label, previous, parent_id)
        if renumbered is not None:
            # RN-106: the "Parágrafo único" right before the "§ 1º" of the same owner is the
            # previous position of the renumbered paragraph (the page does not always strike it,
            # e.g. CLT, art. 634). Only the new position stays; with the same text, it carries
            # the history of the previous one (decision of 04/12/2026). With another text, the
            # page does not say where § 1 came from (CPC/1973, art. 518), and only its own
            # annotations count.
            self._remove(renumbered)
            self.report.paragrafos_unicos_renumerados.append(renumbered.id)

        rest, annotations = ler_anotacoes(label.resto)
        node = Node(
            id=canonical_id,
            level=label.nivel,
            parent_id=parent_id,
            label=label.rotulo,
            texts=[rest] if rest else [],
            annotations=annotations,
            source_id=f"linha{n}",
            order=label.ordem,
        )
        if renumbered is not None and same_text:
            node.annotations[:0] = renumbered.annotations
        s.nodes[canonical_id] = node
        s.sequence.append(node)
        s.stack.append(node)
        self._settle_pending_penalty(node)
        s.last = node
        s.after_penalty = False
        s.continuation = None
        s.after_heading = False
        s.trigger = node if _TRIGGER.search(rest) else None

    def _parent(self, n: int, label: Rotulo) -> tuple[bool, Node | None]:
        """Parent by the stack of allowed parents; (False, None) when the line is not read."""
        s = self.state
        if label.nivel is NivelDispositivo.ARTIGO:
            s.stack = []
            return True, None
        allowed = PARENTS[label.nivel]
        while s.stack and s.stack[-1].level not in allowed:
            s.stack.pop()
        if (
            label.nivel is NivelDispositivo.ALINEA
            and label.ordem[0] > ord("a")
            and s.stack
            and not self._continue_subclauses(n, label)
        ):
            return False, None
        if not s.stack:
            if label.nivel is NivelDispositivo.ITEM:
                self.outside["sem_rotulo"] += 1  # loose numbering (e.g. a table)
                return False, None
            self._error(n, f"{label.rotulo!r} sem dispositivo pai")
            return False, None
        return True, s.stack[-1]

    def _check_sequence(
        self,
        n: int,
        label: Rotulo,
        canonical_id: str,
        siblings: list[Node],
        previous: Node | None,
    ) -> bool:
        """Order among siblings and repeated labels; False when the line is refused."""
        s = self.state
        # Only the number counts: "§ 1º-A" may come before or after "§ 1º".
        if (
            previous is not None
            and label.ordem[0] < previous.order[0]
            and canonical_id not in s.nodes
        ):
            self._error(n, f"{canonical_id} fora de ordem (depois de {previous.id})")
            return False
        if canonical_id not in s.nodes or s.nodes[canonical_id].removed:
            return True
        old = s.nodes[canonical_id]
        if not self.ignore_strike:
            # Statute in force: the old wording comes struck through and is ignored; a repeated
            # live label is a reading defect (e.g. an unread suffix), never a replacement.
            self._error(n, f"{canonical_id} repetido")
            return False
        if previous is not None and old is not previous and not _is_ancestor(old, previous):
            if label.nivel is NivelDispositivo.ARTIGO:
                self._error(n, f"{canonical_id} repetido fora de sequência")
                return False
            # RN-102 (all struck through): the list restarts; the previous version goes away
            # entirely, from the repeated label onwards.
            for x in siblings[siblings.index(old) + 1 :]:
                self._remove(x)
        self._remove(old)
        self.report.rotulos_repetidos.append(canonical_id)
        return True

    def _settle_pending_penalty(self, node: Node) -> None:
        """Penalty per item: the sibling comes right after the penalty, and the item ends in
        ":" (it announces its own penalty). Without the ":", it is a clause added after the
        owner's penalty."""
        s = self.state
        if s.pending_penalty is None:
            return
        owner, item, penalty_text, annotations = s.pending_penalty
        if (
            node.parent_id == item.parent_id
            and node.level is item.level
            and "".join(item.texts).endswith(":")
        ):
            owner.texts.remove(penalty_text)
            for a in annotations:
                owner.annotations.remove(a)
            item.texts.append(penalty_text)
            item.annotations.extend(annotations)
            if item.parent_id is not None:
                s.penalty_per_item.add(item.parent_id)
        s.pending_penalty = None

    def _continue_subclauses(self, n: int, label: Rotulo) -> bool:
        """ "a) …: I - …; II - …; b) …" (CLT, art. 652): subclause b goes back to the owner of
        subclause a, but only when there are only clauses of that same owner between the two.
        Otherwise, the jump would change the parent silently: it becomes an error (returns
        False)."""
        s = self.state
        previous = chr(label.ordem[0] - 1)
        while previous in "kwy":  # the alphabet of the time had no k, w and y
            previous = chr(ord(previous) - 1)
        if f"{s.stack[-1].id}.ali{previous}" in s.nodes:
            return True  # common case: the natural parent already has the previous subclause
        for i in range(len(s.stack) - 2, -1, -1):
            owner = s.stack[i]
            sister = s.nodes.get(f"{owner.id}.ali{previous}")
            if sister is None or sister.removed:
                continue
            after = [x for x in s.sequence[s.sequence.index(sister) + 1 :] if not x.removed]
            if all(x.level is NivelDispositivo.INCISO and x.parent_id == owner.id for x in after):
                s.stack = s.stack[: i + 1]
                # RN-105 v1.7: the clauses belonged to the subclause; they stay on the owner and
                # go to the list, with their position in the source.
                for x in after:
                    in_source = f"{sister.id}.{x.id.rpartition('.')[2]}"
                    self.report.estrutura_fora_do_padrao[x.id] = in_source
                return True
            self._error(
                n, f"alínea {label.rotulo!r} sem a anterior no pai atual ({s.stack[-1].id})"
            )
            return False
        return True

    def _renumbered_sole_paragraph(
        self, label: Rotulo, previous: Node | None, parent_id: str | None
    ) -> tuple[Node | None, bool]:
        """RN-106 (user decision of 04/12/2026): the sole paragraph in force read right before
        § 1 of the same owner is the previous position of § 1, when § 1 is neither vetoed nor
        repealed (CTN, art. 205: the renumbering fell with the veto). In statutes in force, it
        also requires proof on the page: a "Renumerado" annotation on § 1 or the same text.
        Returns the sole paragraph (or None) and whether the text is the same (only spaces or a
        repeated final period differ)."""
        nothing: tuple[Node | None, bool] = (None, False)
        if (
            label.segmento != "par1"
            or previous is None
            or previous.id != f"{parent_id}.parunico"
            or self.state.last is not previous
        ):
            return nothing
        new_text, new_annotations = ler_anotacoes(label.resto)
        new_text, old_text = limpar(new_text), limpar(" ".join(previous.texts))
        for text in (new_text, old_text):
            if not text or VETOED_MARK.match(text) or REPEALED_MARK.match(text):
                return nothing
        if any(annotation_kind(a) == "revogacao" for a in previous.annotations):
            return nothing
        same = re.sub(r"\.+$", ".", new_text) == re.sub(r"\.+$", ".", old_text)
        if not self.ignore_strike and not (
            same or any(re.match(r"Renumerad", a.verbo, re.I) for a in new_annotations)
        ):
            return nothing
        return previous, same

    def _remove(self, node: Node) -> None:
        for x in self.state.sequence:
            if x is node or x.id.startswith(node.id + "."):
                x.removed = True
        self.state.stack = [x for x in self.state.stack if not x.removed]


def _is_ancestor(old: Node, other: Node) -> bool:
    return other.id.startswith(old.id + ".")


def converter_planalto(
    conteudo: bytes,
    entrada: EntradaCatalogo,
    metadados: MetadadosFonte,
    datas_lexml: DatasLexml | None = None,
) -> ResultadoConversao:
    """Converts the compiled Planalto page into provisions of the base. `datas_lexml` completes
    the date of the amending norm when the source only has the year (RN-107)."""
    lines = linhas_da_pagina(decodificar(conteudo))
    conferir_epigrafe(lines, entrada)
    converter = _Converter(entrada, repealed=entrada.revogado)
    converter.convert(lines)
    report = converter.report
    provisions = ProvisionBuilder(entrada.id, report, datas_lexml).build_all(
        converter.state.sequence
    )
    report.total_dispositivos = len(provisions)
    report.por_nivel = dict(sorted(Counter(d.nivel.value for d in provisions).items()))
    report.por_status = dict(sorted(Counter(d.status.value for d in provisions).items()))
    in_force = [d.id for d in provisions if d.status is StatusDispositivo.VIGENTE]
    report.revogados_com_filhos_vigentes = [
        d.id
        for d in provisions
        if d.status is not StatusDispositivo.VIGENTE
        and any(i.startswith(d.id + ".") for i in in_force)
    ]
    report.linhas_fora_de_dispositivo = dict(sorted(converter.outside.items()))
    numbers = {
        int(m.group(1))
        for d in provisions
        if d.nivel is NivelDispositivo.ARTIGO and (m := re.search(r":art(\d+)", d.id))
    }
    # An article the page simply does not have (not even as repealed): it stays out of the base.
    report.artigos_ausentes = [i for i in range(1, max(numbers, default=0)) if i not in numbers]
    report.lacunas_de_sequencia = sequence_gaps(provisions)
    ids = {d.id for d in provisions}
    report.estrutura_fora_do_padrao = {
        i: in_source for i, in_source in report.estrutura_fora_do_padrao.items() if i in ids
    }
    return ResultadoConversao(metadados, provisions, report, converter.blocks)
