"""RN-107: date of the amending norm from the LexML metadata (URN resolver).

The titles are synthetic, in the format of the resolver pages (made-up numbers).
"""

from datetime import date
from pathlib import Path

import httpx
import pytest

from ipsis.base.lexml import LexmlResolver, StoredDates, date_in_title, norm_urn


def test_rn107_amending_norm_urn() -> None:
    assert norm_urn("lei", "3333", 2020) == "urn:lex:br:federal:lei:2020;3333"
    assert norm_urn("medida.provisoria", "2180-35", 2001) == (
        "urn:lex:br:federal:medida.provisoria:2001;2180-35"
    )


@pytest.mark.parametrize(
    ("title", "expected_value"),
    [
        ("Lei nº 3.333, de 4 de Março de 2020 - Apelido - 3333/20 :: Legislação", date(2020, 3, 4)),
        ("Lei nº 3.333 de 04/03/2020 - LEI-3333-2020-03-04 - 3333/20 :: x", date(2020, 3, 4)),
        ("Lei nº 3.333, de 1º de Março de 2020 - x", date(2020, 3, 1)),
    ],
)
def test_rn107_date_in_the_lexml_title(title: str, expected_value: date) -> None:
    assert date_in_title(title, "lei", "3333", 2020) == expected_value


@pytest.mark.parametrize(
    ("title", "type_", "number", "year"),
    [
        ("Lei nº 3.333, de 4 de Março de 2019 - x", "lei", "3333", 2020),  # another year
        ("Lei nº 3.334, de 4 de Março de 2020 - x", "lei", "3333", 2020),  # another number
        ("Lei Complementar nº 3.333 de 04/03/2020 - x", "lei", "3333", 2020),  # another type
        ("Lei nº 3.333 de 04/03/2020 - x", "lei.complementar", "3333", 2020),  # another type
        ("Lei nº 33.333 de 04/03/2020 - x", "lei", "3333", 2020),  # number only at the end
        ("urn não encontrada", "lei", "3333", 2020),
        ("Verificação de segurança — Senado Federal", "lei", "3333", 2020),
        ("Lei nº 3.333, de 31 de Fevereiro de 2020 - x", "lei", "3333", 2020),  # invalid date
    ],
)
def test_rn107_title_that_does_not_confirm_the_norm_gives_no_date(
    title: str, type_: str, number: str, year: int
) -> None:
    assert date_in_title(title, type_, number, year) is None


@pytest.mark.parametrize(
    ("title", "type_", "number"),
    [
        ("Decreto-Lei nº 5.555, de 4 de Março de 2020 - x", "decreto.lei", "5555"),
        ("Lei Complementar nº 44 de 04/03/2020 - x", "lei.complementar", "44"),
        (
            "Medida Provisória nº 2.180-35, de 4 de Março de 2020 - x",
            "medida.provisoria",
            "2180-35",
        ),
    ],
)
def test_rn107_date_in_the_title_of_other_types(title: str, type_: str, number: str) -> None:
    assert date_in_title(title, type_, number, 2020) == date(2020, 3, 4)


def _resolver(responses: list[tuple[int, str]]) -> tuple[LexmlResolver, list[str]]:
    requests: list[str] = []
    queue = list(responses)

    def handle(req: httpx.Request) -> httpx.Response:
        requests.append(str(req.url))
        status, title = queue.pop(0)
        return httpx.Response(status, text=f"<html><title>{title}</title></html>")

    client = httpx.Client(transport=httpx.MockTransport(handle))
    return LexmlResolver(client, waits=(0, 0)), requests


def test_rn107_stored_dates_query_once_and_reproduce_offline(tmp_path: Path) -> None:
    path = tmp_path / "datas.json"
    network, requests = _resolver([(503, ""), (200, "Lei nº 3.333 de 04/03/2020 - x")])
    dates = StoredDates(path, network)
    assert dates("lei", "3333", 2020) == date(2020, 3, 4)
    assert dates("lei", "3333", 2020) == date(2020, 3, 4)
    assert len(requests) == 2  # one 503 and the retry; the second call does not reach the network
    dates.save()
    offline = StoredDates(path, None)
    assert offline("lei", "3333", 2020) == date(2020, 3, 4)
    assert offline("lei", "4444", 2020) is None  # offline and without a stored answer


def test_rn107_dates_lexml_unavailable_stores_nothing(tmp_path: Path) -> None:
    path = tmp_path / "datas.json"
    network, _ = _resolver([(503, ""), (503, ""), (503, "")])
    dates = StoredDates(path, network)
    assert dates("lei", "3333", 2020) is None
    assert dates.failures == 1
    dates.save()
    assert StoredDates(path, None).answers == {}


def test_rn107_answer_that_does_not_confirm_the_norm_is_not_stored(tmp_path: Path) -> None:
    """ "urn não encontrada" (or another 200 page without the date) is not a final answer: the
    next online ingestion queries again (RN-109), for example for a newly indexed law."""
    path = tmp_path / "datas.json"
    network, requests = _resolver([(200, "Resolver de URN :: urn não encontrada")])
    dates = StoredDates(path, network)
    assert dates("lei", "3333", 2020) is None
    assert dates("lei", "3333", 2020) is None
    assert len(requests) == 1 and dates.inconclusive == 1
    dates.save()
    assert StoredDates(path, None).answers == {}
    network2, _ = _resolver([(200, "Lei nº 3.333 de 04/03/2020 - x")])
    assert StoredDates(path, network2)("lei", "3333", 2020) == date(2020, 3, 4)


def test_rn107_rate_limit_retries(tmp_path: Path) -> None:
    network, requests = _resolver([(429, ""), (200, "Lei nº 3.333 de 04/03/2020 - x")])
    assert StoredDates(tmp_path / "d.json", network)("lei", "3333", 2020) == date(2020, 3, 4)
    assert len(requests) == 2


# --- Surviving mutants of RN-1xx ---------------------------------------------------------------


def test_rn107_another_reissue_of_the_measure_gives_no_date() -> None:
    """RN-107: the date is that of the amending norm; each reissue ("-35") has its own."""
    title = "Medida Provisória nº 3.333-34, de 4 de Março de 2020 - x"
    assert date_in_title(title, "medida.provisoria", "3333-35", 2020) is None
