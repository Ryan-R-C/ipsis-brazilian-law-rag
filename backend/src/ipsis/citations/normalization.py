"""Citation normalization (RN-301 to RN-305)."""

from dataclasses import dataclass, replace
from datetime import date

from ipsis.citations.provisions import ProvisionReader, segments
from ipsis.citations.statutes import WrittenNorm, resolve_statute
from ipsis.citations.text import fold
from ipsis.clock import today_in_brazil
from ipsis.domain import Citation, CitationType

__all__ = ["NormalizedCitation", "WrittenNorm", "normalize_citation", "read_provision"]


@dataclass(frozen=True, slots=True)
class NormalizedCitation:
    """A citation with its statute resolved and its canonical ID. An extra type (section 4 is a
    minimum contract): it carries what the validator needs for steps 1 and 3a and for the T2 of
    an invalid Roman numeral (RN-402)."""

    citacao: Citation
    diploma_id: str | None = None  # RN-301: resolved by the dictionary or by type+number+year
    norma: WrittenNorm | None = None  # written by number, without an RN-101/102 statute
    apelido_desconhecido: bool = False  # RN-402, step 1d
    diplomas_possiveis: tuple[str, ...] = ()  # RN-402, step 1e
    caminho: str | None = None  # canonical ID without the statute (RN-303)
    caminho_alternativo: str | None = None  # reading at the correct level (RN-305)
    hierarquia_impossivel: bool = False  # RN-305
    romano_invalido: bool = False  # RN-304: the citation gets T2
    # Written provision that does not read as a provision (e.g. from the LLM): in doubt,
    # DIVERGENTE (RN-503). The rule extraction does not produce this case.
    dispositivo_ilegivel: bool = False
    # RN-302 v1.6: chained suffix ("art. 359-M-A"), with no RN-303 ID (RN-402: FORA_DA_BASE).
    sufixo_encadeado: bool = False

    @property
    def dispositivo_id(self) -> str | None:
        if self.diploma_id is None or self.caminho is None:
            return None
        return f"{self.diploma_id}:{self.caminho}"

    @property
    def leitura_alternativa_id(self) -> str | None:
        if self.diploma_id is None or self.caminho_alternativo is None:
            return None
        return f"{self.diploma_id}:{self.caminho_alternativo}"


def read_provision(written: str) -> tuple[str | None, str | None, bool, bool, bool] | None:
    """Reads a `dispositivo_escrito` of a single provision. Returns (path, alternative,
    impossible hierarchy, invalid Roman numeral, chained suffix), or None if it is not a
    recognizable provision."""
    text = written.strip()
    reader = ProvisionReader(fold(text), text)
    chain = reader.chain(0, len(text))
    if chain is None or chain.fim != len(text):
        return None
    paths = chain.paths(max_intervalo=1)
    if len(paths) != 1:
        return None
    s = segments(paths[0])
    return s.caminho, s.alternativo, s.hierarquia_impossivel, s.romano_invalido, s.sufixo_encadeado


def normalize_citation(citation: Citation, *, today: date | None = None) -> NormalizedCitation:
    """RN-301 to RN-305."""
    d = resolve_statute(citation.diploma_escrito, today or today_in_brazil())
    base = NormalizedCitation(
        citation,
        diploma_id=d.diploma_id,
        norma=d.norma,
        apelido_desconhecido=d.apelido_desconhecido,
        diplomas_possiveis=d.diplomas_possiveis,
    )
    if citation.tipo is CitationType.GENERIC or citation.dispositivo_escrito is None:
        return base
    parsed = read_provision(citation.dispositivo_escrito)
    if parsed is None:
        return replace(base, dispositivo_ilegivel=True)
    path, alternative, impossible, invalid, chained = parsed
    return replace(
        base,
        caminho=path,
        caminho_alternativo=alternative,
        hierarquia_impossivel=impossible,
        romano_invalido=invalid,
        sufixo_encadeado=chained,
    )
