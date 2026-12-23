"""LexML lookups: T1 and FORA_DA_BASE in the generator (RN-803) and in the validator (RN-402,
step 1).

Uses the URN resolver (`/urn/urn:lex:br:federal:<type>:{year};{number}`, with `lei`,
`lei.complementar` or `decreto.lei`): LexML's SRU search falls
into the anti-robot check from the cloud, but the resolver answers (finding of 01/12/2026). The
answers are stored so the test set can be regenerated without network (RN-806).
"""

import json
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import httpx

from ipsis.clock import today_in_brazil
from ipsis.domain import StatuteType
from ipsis.official_sources import require_official_source

RESOLVER_URL = "https://www.lexml.gov.br/urn/"
_TITLE = re.compile(r"<title>\s*([^<]*)", re.IGNORECASE)
NOT_FOUND = "urn não encontrada"  # the resolver's page title, in Portuguese


@dataclass(frozen=True, slots=True)
class LexmlAnswer:
    """The result of one lookup: `exists` is None when the answer is not conclusive."""

    urn: str
    exists: bool | None
    title: str
    queried_at: date

    def as_evidence(self) -> dict[str, Any]:
        """The evidence stored with the generated case (keys are data, RN-803)."""
        return {
            "fonte": "LexML (resolvedor de URN)",
            "urn": self.urn,
            "url": RESOLVER_URL + self.urn,
            "existe": self.exists,
            "titulo": self.title,
            "consultado_em": self.queried_at.isoformat(),
        }


class LexmlLookup(Protocol):
    def query_law(self, number: int, year: int) -> LexmlAnswer: ...


@runtime_checkable
class NormResolver(Protocol):
    """A lookup of any type of norm that `STATUTE_URNS` knows (RN-402, step 1)."""

    def query_norm(self, type_: StatuteType, number: int, year: int) -> LexmlAnswer: ...


# RN-402, step 1: the types a citation can name by type + number + year, with the LexML URN type
# and the start of the resolver's title. The URN types of complementary laws and decree-laws were
# confirmed by the resolver's answers stored for RN-107 (`dados/fontes/lexml/datas_normas.json`).
STATUTE_URNS: dict[StatuteType, tuple[str, str]] = {
    StatuteType.LAW: ("lei", r"Lei"),
    StatuteType.COMPLEMENTARY_LAW: ("lei.complementar", r"Lei\s+Complementar"),
    StatuteType.DECREE_LAW: ("decreto.lei", r"Decreto[-\s]?Lei"),
}


def statute_urn(type_: StatuteType, number: int, year: int) -> str:
    """E.g. urn:lex:br:federal:lei.complementar:1975;24. KeyError for a type without a URN."""
    return f"urn:lex:br:federal:{STATUTE_URNS[type_][0]}:{year};{number}"


def law_urn(number: int, year: int) -> str:
    return statute_urn(StatuteType.LAW, number, year)


def interpret(
    urn: str,
    number: int,
    year: int,
    html: str,
    today: date,
    type_: StatuteType = StatuteType.LAW,
) -> LexmlAnswer:
    """Reads the title of the resolver's page. Only "urn não encontrada" proves the norm does not
    exist; existence requires the type, the number and the year in the title."""
    m = _TITLE.search(html)
    title = " ".join(m[1].split()) if m else ""
    thousands = f"{number:,}".replace(",", ".")
    name = STATUTE_URNS[type_][1]
    exists: bool | None
    if NOT_FOUND in title.casefold():
        exists = False
    # (?![\d.]): "nº 2" must not match "nº 2.024" (a prefix followed by the thousands dot).
    elif re.match(rf"{name} n[ºo°] {re.escape(thousands)}(?![\d.])", title) and re.search(
        rf"\b{year}\b", title
    ):
        exists = True
    else:
        exists = None
    return LexmlAnswer(urn, exists, title[:200], today)


class LexmlResolver:
    """The real lookup, over the network."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        waits: tuple[float, ...] = (5.0, 20.0, 60.0),
        pause: float = 0.0,
    ) -> None:
        self._client = client or httpx.Client(timeout=60.0, follow_redirects=True)
        self._waits = waits  # retries after 5xx, 429 or a connection failure
        self._pause = pause  # between lookups, so as not to overload the resolver

    def title(self, urn: str) -> str | None:
        """The title of the resolver's page, or None if it did not answer after the retries.
        The anti-robot check page also counts as no answer."""
        url = RESOLVER_URL + urn
        require_official_source(url)
        for wait in (*self._waits, None):
            time.sleep(self._pause)
            try:
                response = self._client.get(url)
            except httpx.TransportError:
                response = None
            if response is not None and response.status_code < 500 and response.status_code != 429:
                if response.status_code != 200:
                    return None
                m = _TITLE.search(response.text)
                title = " ".join(m[1].split()) if m else ""
                return None if _ANTI_ROBOT in title.casefold() else title
            if wait is None:
                return None
            time.sleep(wait)
        return None

    def query_law(self, number: int, year: int) -> LexmlAnswer:
        return self.query_norm(StatuteType.LAW, number, year)

    def query_norm(self, type_: StatuteType, number: int, year: int) -> LexmlAnswer:
        urn = statute_urn(type_, number, year)
        url = RESOLVER_URL + urn
        require_official_source(url)
        response = self._client.get(url)
        response.raise_for_status()
        return interpret(urn, number, year, response.text, today_in_brazil(), type_)


class MissingLookup(RuntimeError):
    """A lookup absent from the stored file, with the network off."""


class StoredLookup:
    """Answers stored in JSON; queries the network (if any) only for what is missing."""

    def __init__(self, path: Path, network: LexmlLookup | NormResolver | None = None) -> None:
        self._path = path
        # A law is asked with `query_law`; the other types need a network with `query_norm`
        # (RN-402, step 1). Without one, a missing answer raises `MissingLookup`, which the
        # validator's lookup turns into step 1c.
        self._network = network
        self._data: dict[str, dict[str, Any]] = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        )
        self.new = 0

    def query_law(self, number: int, year: int) -> LexmlAnswer:
        return self.query_norm(StatuteType.LAW, number, year)

    def query_norm(self, type_: StatuteType, number: int, year: int) -> LexmlAnswer:
        urn = statute_urn(type_, number, year)
        if urn not in self._data:
            if self._network is None:
                raise MissingLookup(urn)
            if isinstance(self._network, NormResolver):
                r = self._network.query_norm(type_, number, year)
            elif type_ is StatuteType.LAW:
                r = self._network.query_law(number, year)
            else:
                raise MissingLookup(urn)
            self._data[urn] = {
                "existe": r.exists,
                "titulo": r.title,
                "consultado_em": r.queried_at.isoformat(),
            }
            self.new += 1
        d = self._data[urn]
        return LexmlAnswer(urn, d["existe"], d["titulo"], date.fromisoformat(d["consultado_em"]))

    def save(self, used: set[str] | None = None) -> None:
        """Writes the answers (only the used ones, if given), in a stable order."""
        data = {k: v for k, v in self._data.items() if used is None or k in used}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(dict(sorted(data.items())), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


# --- RN-107: date of the amending norm ----------------------------------------------------------

_ANTI_ROBOT = "verificação de segurança"
_URN_NAMES = {
    "lei": r"Lei",
    "lei.complementar": r"Lei\s+Complementar",
    "decreto.lei": r"Decreto[-\s]?Lei",
    "medida.provisoria": r"Medida\s+Provis[óo]ria",
}
_MONTHS = {
    m: i
    for i, m in enumerate(
        (
            "janeiro",
            "fevereiro",
            "março",
            "abril",
            "maio",
            "junho",
            "julho",
            "agosto",
            "setembro",
            "outubro",
            "novembro",
            "dezembro",
        ),
        1,
    )
}
_TITLE_DATE = re.compile(
    r"\s*,?\s+de\s+(?:(\d{1,2})[º°o]?\s+de\s+([^\W\d_]+)\s+de\s+(\d{4})|(\d{2})/(\d{2})/(\d{4}))\b"
)


def norm_urn(urn_type: str, number: str, year: int) -> str:
    """URN with the year only (the resolver accepts it), e.g. urn:lex:br:federal:lei:2020;3333."""
    return f"urn:lex:br:federal:{urn_type}:{year};{number}"


def date_in_title(title: str, urn_type: str, number: str, year: int) -> date | None:
    """RN-107: the norm's date, read from the resolver's title. It only counts if the title starts
    with the same type and number and the date is in the same year; otherwise, None."""
    name = _URN_NAMES.get(urn_type)
    base, _, reissue = number.partition("-")
    if name is None or not base.isdigit():
        return None
    thousands = f"{int(base):,}".replace(",", ".")
    num = rf"(?:{re.escape(thousands)}|{base})" + (rf"-{re.escape(reissue)}" if reissue else "")
    m = re.match(rf"{name}\s+n[ºo°]\.?\s*{num}(?![\d-]|\.\d)", title, re.IGNORECASE)
    if m is None:
        return None
    d = _TITLE_DATE.match(title, m.end())
    if d is None:
        return None
    try:
        if d[1]:
            month = _MONTHS.get(d[2].casefold())
            found = date(int(d[3]), month, int(d[1])) if month else None
        else:
            found = date(int(d[6]), int(d[5]), int(d[4]))
    except ValueError:
        return None
    return found if found is not None and found.year == year else None


class StoredDates:
    """RN-107: the date of the amending norm from LexML, with the answers stored in versioned
    JSON, so the base comes out the same without network. Without network or without an answer,
    returns None, and the adapter counts the case. Only an answer that confirms the date is
    stored: "urn não encontrada" or another inconclusive page is asked again on the next ingestion
    with network (e.g. a law not yet indexed), and without network gives the same None."""

    def __init__(self, path: Path, network: LexmlResolver | None) -> None:
        self._path = path
        self._network = network
        self.answers: dict[str, dict[str, str]] = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        )
        self._unanswered: set[str] = set()
        self.new = 0
        self.failures = 0  # no answer from the resolver
        self.inconclusive = 0  # answered, but without confirming the norm

    def __call__(self, urn_type: str, number: str, year: int) -> date | None:
        urn = norm_urn(urn_type, number, year)
        if urn not in self.answers:
            if self._network is None or urn in self._unanswered:
                return None
            title = self._network.title(urn)
            if title is None:
                self._unanswered.add(urn)
                self.failures += 1
                return None
            if date_in_title(title, urn_type, number, year) is None:
                self._unanswered.add(urn)
                self.inconclusive += 1
                return None
            self.answers[urn] = {
                "titulo": title[:200],
                "consultado_em": today_in_brazil().isoformat(),
            }
            self.new += 1
        return date_in_title(self.answers[urn]["titulo"], urn_type, number, year)

    def save(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(
            json.dumps(dict(sorted(self.answers.items())), ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


class LexmlNormLookup:
    """The validator's `NormLookup` (RN-402, step 1) over a `NormResolver`.

    Laws, complementary laws and decree-laws are looked up (`STATUTE_URNS`); another type, an
    inconclusive answer or a failed lookup return None, which the validator treats as LexML
    unavailable (step 1c). `exists` follows the validator's protocol.
    """

    def __init__(self, lookup: NormResolver) -> None:
        self._lookup = lookup

    def exists(self, type: StatuteType, number: int, year: int) -> bool | None:
        if type not in STATUTE_URNS:
            return None
        try:
            return self._lookup.query_norm(type, number, year).exists
        except Exception:  # RN-503: a failed lookup decides nothing
            return None


class NormLookup(Protocol):
    """Shape of `validator.validation.NormLookup`, repeated here so `base` does not import
    `validator`.
    None: unavailable or inconclusive (RN-402, 1c)."""

    def exists(self, type: StatuteType, number: int, year: int) -> bool | None: ...


class MemoizedNormLookup:
    """Keeps the LexML answers in memory (type, number and year only; no text). An inconclusive
    answer is not kept, so the next citation asks again."""

    def __init__(self, lookup: NormLookup) -> None:
        self._lookup = lookup
        self._memo: dict[tuple[StatuteType, int, int], bool | None] = {}

    def exists(self, type: StatuteType, number: int, year: int) -> bool | None:
        key = (type, number, year)
        if key not in self._memo:
            answer = self._lookup.exists(type, number, year)
            if answer is None:
                return None
            self._memo[key] = answer
        return self._memo[key]


class NoNormLookup:
    """LexML turned off (`IPSIS_CONSULTAR_LEXML=0`): every answer is inconclusive (RN-402, 1c)."""

    def exists(self, type: StatuteType, number: int, year: int) -> bool | None:
        return None
