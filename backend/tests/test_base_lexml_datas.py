"""RN-107: data da norma alteradora pelos metadados do LexML (resolvedor de URN).

Os títulos são sintéticos, no formato das páginas do resolvedor (números fictícios).
"""

from datetime import date
from pathlib import Path

import httpx
import pytest

from ipsis.base.lexml import LexmlResolver, StoredDates, date_in_title, norm_urn


def test_rn107_urn_da_norma_alteradora() -> None:
    assert norm_urn("lei", "3333", 2020) == "urn:lex:br:federal:lei:2020;3333"
    assert norm_urn("medida.provisoria", "2180-35", 2001) == (
        "urn:lex:br:federal:medida.provisoria:2001;2180-35"
    )


@pytest.mark.parametrize(
    ("titulo", "esperada"),
    [
        ("Lei nº 3.333, de 4 de Março de 2020 - Apelido - 3333/20 :: Legislação", date(2020, 3, 4)),
        ("Lei nº 3.333 de 04/03/2020 - LEI-3333-2020-03-04 - 3333/20 :: x", date(2020, 3, 4)),
        ("Lei nº 3.333, de 1º de Março de 2020 - x", date(2020, 3, 1)),
    ],
)
def test_rn107_data_no_titulo_do_lexml(titulo: str, esperada: date) -> None:
    assert date_in_title(titulo, "lei", "3333", 2020) == esperada


@pytest.mark.parametrize(
    ("titulo", "tipo", "numero", "ano"),
    [
        ("Lei nº 3.333, de 4 de Março de 2019 - x", "lei", "3333", 2020),  # outro ano
        ("Lei nº 3.334, de 4 de Março de 2020 - x", "lei", "3333", 2020),  # outro número
        ("Lei Complementar nº 3.333 de 04/03/2020 - x", "lei", "3333", 2020),  # outro tipo
        ("Lei nº 3.333 de 04/03/2020 - x", "lei.complementar", "3333", 2020),  # outro tipo
        ("Lei nº 33.333 de 04/03/2020 - x", "lei", "3333", 2020),  # número só no fim
        ("urn não encontrada", "lei", "3333", 2020),
        ("Verificação de segurança — Senado Federal", "lei", "3333", 2020),
        ("Lei nº 3.333, de 31 de Fevereiro de 2020 - x", "lei", "3333", 2020),  # data inválida
    ],
)
def test_rn107_titulo_que_nao_confirma_a_norma_nao_da_data(
    titulo: str, tipo: str, numero: str, ano: int
) -> None:
    assert date_in_title(titulo, tipo, numero, ano) is None


@pytest.mark.parametrize(
    ("titulo", "tipo", "numero"),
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
def test_rn107_data_no_titulo_dos_outros_tipos(titulo: str, tipo: str, numero: str) -> None:
    assert date_in_title(titulo, tipo, numero, 2020) == date(2020, 3, 4)


def _resolver(respostas: list[tuple[int, str]]) -> tuple[LexmlResolver, list[str]]:
    pedidos: list[str] = []
    fila = list(respostas)

    def tratar(req: httpx.Request) -> httpx.Response:
        pedidos.append(str(req.url))
        status, titulo = fila.pop(0)
        return httpx.Response(status, text=f"<html><title>{titulo}</title></html>")

    cliente = httpx.Client(transport=httpx.MockTransport(tratar))
    return LexmlResolver(cliente, waits=(0, 0)), pedidos


def test_rn107_datas_guardadas_consultam_uma_vez_e_reproduzem_sem_rede(tmp_path: Path) -> None:
    caminho = tmp_path / "datas.json"
    rede, pedidos = _resolver([(503, ""), (200, "Lei nº 3.333 de 04/03/2020 - x")])
    datas = StoredDates(caminho, rede)
    assert datas("lei", "3333", 2020) == date(2020, 3, 4)
    assert datas("lei", "3333", 2020) == date(2020, 3, 4)
    assert len(pedidos) == 2  # um 503 e a nova tentativa; a segunda chamada não vai à rede
    datas.save()
    sem_rede = StoredDates(caminho, None)
    assert sem_rede("lei", "3333", 2020) == date(2020, 3, 4)
    assert sem_rede("lei", "4444", 2020) is None  # sem rede e sem resposta guardada


def test_rn107_datas_lexml_indisponivel_nao_guarda_nada(tmp_path: Path) -> None:
    caminho = tmp_path / "datas.json"
    rede, _ = _resolver([(503, ""), (503, ""), (503, "")])
    datas = StoredDates(caminho, rede)
    assert datas("lei", "3333", 2020) is None
    assert datas.failures == 1
    datas.save()
    assert StoredDates(caminho, None).answers == {}


def test_rn107_resposta_que_nao_confirma_a_norma_nao_e_guardada(tmp_path: Path) -> None:
    """ "urn não encontrada" (ou outra página 200 sem a data) não vira resposta definitiva: a
    próxima ingestão com rede consulta de novo (RN-109), por exemplo uma lei recém-indexada."""
    caminho = tmp_path / "datas.json"
    rede, pedidos = _resolver([(200, "Resolver de URN :: urn não encontrada")])
    datas = StoredDates(caminho, rede)
    assert datas("lei", "3333", 2020) is None
    assert datas("lei", "3333", 2020) is None
    assert len(pedidos) == 1 and datas.inconclusive == 1
    datas.save()
    assert StoredDates(caminho, None).answers == {}
    rede2, _ = _resolver([(200, "Lei nº 3.333 de 04/03/2020 - x")])
    assert StoredDates(caminho, rede2)("lei", "3333", 2020) == date(2020, 3, 4)


def test_rn107_limite_de_requisicoes_tenta_de_novo(tmp_path: Path) -> None:
    rede, pedidos = _resolver([(429, ""), (200, "Lei nº 3.333 de 04/03/2020 - x")])
    assert StoredDates(tmp_path / "d.json", rede)("lei", "3333", 2020) == date(2020, 3, 4)
    assert len(pedidos) == 2
