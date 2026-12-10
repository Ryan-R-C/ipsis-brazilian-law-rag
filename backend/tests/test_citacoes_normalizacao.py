"""RN-301 a RN-305: normalização de citações."""

from datetime import date

import pytest

from ipsis.base.files import read_statutes
from ipsis.base.rn_statutes import RN_STATUTES
from ipsis.citations.normalization import NormalizedCitation, WrittenNorm, normalize_citation
from ipsis.domain import Citation, CitationType, ExtractionMethod, StatuteType

from .conftest import DIR_BASE

HOJE = date(2026, 12, 1)


def norm(diploma: str | None, dispositivo: str | None = "art. 1º") -> NormalizedCitation:
    tipo = CitationType.SPECIFIC if dispositivo else CitationType.GENERIC
    c = Citation(0, 1, "x", tipo, diploma, dispositivo, None, ExtractionMethod.RULE)
    return normalize_citation(c, today=HOJE)


def test_rn301_diplomas_rn_conferem_com_a_base() -> None:
    rn = {d.id: d for d in RN_STATUTES}
    for d in read_statutes(DIR_BASE):
        assert (rn[d.id].type, rn[d.id].number, rn[d.id].year) == (
            d.type,
            d.number,
            d.enacted_on.year,
        )


@pytest.mark.parametrize(
    ("escrito", "esperado"),
    [("CC", "CC"), ("Código  civil", "CC"), ("CODIGO CIVIL", "CC"), ("CPC/73", "CPC_1973")],
)
def test_rn301_resolve_pelo_dicionario(escrito: str, esperado: str) -> None:
    assert norm(escrito).statute_id == esperado


@pytest.mark.parametrize(
    ("escrito", "esperado"),
    [
        ("Lei 13.709/2018", "LGPD"),
        ("Lei nº 13.709, de 14 de agosto de 2018", "LGPD"),
        ("Lei 8.078/90", "CDC"),
        ("DL 5.452/43", "CLT"),
        ("Decreto-Lei nº 2.848/1940", "CP"),
    ],
)
def test_rn301_resolve_por_tipo_numero_e_ano(escrito: str, esperado: str) -> None:
    n = norm(escrito)
    assert (n.statute_id, n.unknown_alias) == (esperado, False)


def test_rn301_norma_fora_das_rn_fica_por_numero() -> None:
    n = norm("Lei nº 10.406/2003")
    assert n.statute_id is None
    assert n.norm == WrittenNorm(StatuteType.LAW, 10406, 2003)
    n = norm("Lei Complementar nº 95/98")
    assert n.norm == WrittenNorm(StatuteType.COMPLEMENTARY_LAW, 95, 1998)


def test_rn301_lei_sem_ano_resolve_se_unica_nas_rn() -> None:
    assert norm("Lei 13.709").statute_id == "LGPD"
    n = norm("Lei 9.999")
    assert (n.statute_id, n.norm, n.possible_statutes) == (
        None,
        WrittenNorm(StatuteType.LAW, 9999, None),
        (),
    )
    assert norm("Decreto-Lei 10.406").statute_id is None  # tipo diferente


@pytest.mark.parametrize("escrito", ["Estatuto do Idoso", "CPC/1939", "Decreto nº 9.580/2018"])
def test_rn301_apelido_fora_do_dicionario_nao_resolve(escrito: str) -> None:
    n = norm(escrito)
    assert (n.statute_id, n.norm, n.unknown_alias) == (None, None, True)


@pytest.mark.parametrize(
    ("dispositivo", "caminho"),
    [
        ("art. 5º", "art5"),
        ("artigo 1.015", "art1015"),
        ("art. 1.071-A", "art1071A"),
        ("art. 5º-a", "art5A"),
        ("art. 5º, LXXVIII", "art5.inc78"),
        ("inciso LXXVIII do art. 5º", "art5.inc78"),
        ("art. 5º, § 1º, I", "art5.par1.inc1"),
        ("art. 927, parágrafo único", "art927.parunico"),
        ("caput do art. 5º", "art5.cpt"),
        ("inciso I do caput do art. 5º", "art5.inc1"),
        ("alínea “a” do inciso I do art. 3º", "art3.inc1.alia"),
        ("inciso I-A do art. 3º", "art3.inc1A"),
        ("§ 2º-B do art. 3º", "art3.par2B"),
    ],
)
def test_rn302_rn303_id_canonico(dispositivo: str, caminho: str) -> None:
    n = norm("CF", dispositivo)
    assert (n.path, n.provision_id) == (caminho, f"CF:{caminho}")
    assert not n.impossible_hierarchy and not n.invalid_roman


@pytest.mark.parametrize("dispositivo", ["inciso IIII do art. 5º", "art. 5º, VX"])
def test_rn304_romano_invalido(dispositivo: str) -> None:
    n = norm("CF", dispositivo)
    assert n.invalid_roman and n.provision_id is None


@pytest.mark.parametrize(
    ("dispositivo", "escrito", "alternativa"),
    [
        ("§ LXXVIII do art. 5º", "art5.par78", "art5.inc78"),
        ("art. 5º, § II", "art5.par2", "art5.inc2"),
        ("inciso 3 do art. 5º", "art5.inc3", "art5.par3"),
        ("alínea a do inciso 2º do art. 5º", "art5.inc2.alia", "art5.par2.alia"),
    ],
)
def test_rn305_hierarquia_impossivel(dispositivo: str, escrito: str, alternativa: str) -> None:
    n = norm("CF", dispositivo)
    assert n.impossible_hierarchy
    assert (n.provision_id, n.alternative_reading_id) == (f"CF:{escrito}", f"CF:{alternativa}")


def test_rn207_generica_nao_tem_dispositivo() -> None:
    n = norm("CC", None)
    assert (n.statute_id, n.path, n.provision_id) == ("CC", None, None)
