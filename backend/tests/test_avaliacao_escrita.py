"""Escrita de citações pelo gerador (RN-202, RN-302 e RN-303).

Os IDs aqui só exercitam a forma; nenhum texto legal é usado.
"""

import pytest

from evaluation.generator.writing import (
    Forma,
    escrever_citacao,
    escrever_dispositivo,
    escrever_t7,
    genero_do_apelido,
    numero_legal,
    romano,
)


@pytest.mark.parametrize(
    ("n", "esperado"),
    [(1, "1º"), (9, "9º"), (10, "10"), (1015, "1.015"), (2046, "2.046")],
)
def test_rn302_numero_ordinal_ate_nove_e_ponto_de_milhar(n: int, esperado: str) -> None:
    assert numero_legal(n) == esperado


@pytest.mark.parametrize(("n", "esperado"), [(1, "I"), (4, "IV"), (9, "IX"), (78, "LXXVIII")])
def test_rn304_romano(n: int, esperado: str) -> None:
    assert romano(n) == esperado


@pytest.mark.parametrize(
    ("id_", "forma", "esperado", "genero"),
    [
        ("X:art186", Forma.DESCENDENTE, "art. 186", "m"),
        ("X:art1015", Forma.DESCENDENTE, "art. 1.015", "m"),
        ("X:art206A", Forma.DESCENDENTE, "art. 206-A", "m"),
        ("X:art5.inc78", Forma.VIRGULA, "art. 5º, LXXVIII", "m"),
        ("X:art5.inc78", Forma.DESCENDENTE, "inciso LXXVIII do art. 5º", "m"),
        ("X:art5.par1", Forma.DESCENDENTE, "§ 1º do art. 5º", "m"),
        ("X:art5.par3A", Forma.VIRGULA, "art. 5º, § 3º-A", "m"),
        ("X:art9.parunico", Forma.VIRGULA, "art. 9º, parágrafo único", "m"),
        ("X:art9.parunico", Forma.DESCENDENTE, "parágrafo único do art. 9º", "m"),
        ("X:art1.inc5A", Forma.VIRGULA, "art. 1º, V-A", "m"),
        ("X:art7.inc1.alia", Forma.DESCENDENTE, "alínea a do inciso I do art. 7º", "f"),
        ("X:art7.inc1.alia", Forma.VIRGULA, "alínea a do inciso I do art. 7º", "f"),
        ("X:art7.par2.inc3", Forma.DESCENDENTE, "inciso III do § 2º do art. 7º", "m"),
    ],
)
def test_rn202_escrita_do_id_nas_formas_reconhecidas(
    id_: str, forma: Forma, esperado: str, genero: str
) -> None:
    assert escrever_dispositivo(id_, forma) == (esperado, genero)


def test_rn202_artigo_por_extenso() -> None:
    assert escrever_dispositivo("X:art186", Forma.DESCENDENTE, por_extenso=True) == (
        "artigo 186",
        "m",
    )


@pytest.mark.parametrize(
    ("apelido", "genero"),
    [
        ("CF/88", "f"),
        ("Constituição", "f"),
        ("Carta Magna", "f"),
        ("LGPD", "f"),
        ("CLT", "f"),
        ("CC", "m"),
        ("Código de Processo Civil", "m"),
        ("NCPC", "m"),
        ("ECA", "m"),
    ],
)
def test_genero_do_apelido(apelido: str, genero: str) -> None:
    assert genero_do_apelido(apelido) == genero


def test_rn202_citacao_artigo_mais_diploma() -> None:
    assert escrever_citacao("X:art186", "CC", Forma.DESCENDENTE) == ("art. 186 do CC", "m")
    assert escrever_citacao("X:art5.inc78", "CF", Forma.VIRGULA) == (
        "art. 5º, LXXVIII, da CF",
        "m",
    )


def test_rn202_citacao_diploma_mais_artigo() -> None:
    assert escrever_citacao("X:art5", "CF/88", Forma.DIPLOMA_PRIMEIRO) == ("CF/88, art. 5º", "f")


def test_rn204_citacao_sem_diploma() -> None:
    assert escrever_citacao("X:art186", None, Forma.DESCENDENTE) == ("art. 186", "m")


def test_rn305_escrita_t7() -> None:
    assert escrever_t7("X:art5.inc78", "CF") == "§ LXXVIII do art. 5º da CF"
    assert escrever_t7("X:art10.par2", "CC") == "inciso 2 do art. 10 do CC"
