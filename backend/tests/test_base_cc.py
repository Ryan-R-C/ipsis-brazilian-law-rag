"""A base versionada do CC confere com a estrutura da fonte (RN-101 a RN-109, RN-303).

Os testes marcados `fonte` comparam com o bruto em cache (`dados/cache/CC.json`) e são pulados
quando o cache não existe (por exemplo, no CI antes da ingestão).
"""

import hashlib
import json
import re
from typing import Any

import pytest

from ipsis.base.arquivos import ler_diplomas, ler_dispositivos
from ipsis.dominio import Dispositivo, NivelDispositivo, StatusDispositivo
from ipsis.ingestao.arvore_normas import NIVEIS, converter_arvore, limpar_texto
from ipsis.ingestao.catalogo import CATALOGO
from tests.conftest import DIR_BASE, DIR_CACHE, id_fonte, nos_da_fonte, versoes

CACHE_CC = DIR_CACHE / "CC.json"


@pytest.fixture(scope="module")
def base_cc() -> list[Dispositivo]:
    dispositivos = ler_dispositivos(DIR_BASE, "CC")
    assert dispositivos, "dados/base/CC.jsonl ausente: rode a ingestão do CC"
    return dispositivos


@pytest.fixture(scope="module")
def bruto_cc() -> dict[str, Any]:
    if not CACHE_CC.exists():
        pytest.skip("cache da fonte ausente (rode a ingestão do CC)")
    dados: dict[str, Any] = json.loads(CACHE_CC.read_text(encoding="utf-8"))
    return dados


def _numero_artigo(d: Dispositivo) -> int:
    m = re.match(r"^CC:art(\d+)[A-Z]*$", d.id)
    assert m, d.id
    return int(m.group(1))


def test_rn101_rn104_cc_registrado_com_fonte_oficial() -> None:
    (cc,) = [d for d in ler_diplomas(DIR_BASE) if d.id == "CC"]
    e = CATALOGO["CC"]
    assert (cc.tipo, cc.numero, cc.data, cc.revogado) == (e.tipo, e.numero, e.data, e.revogado)
    assert cc.url == e.url and cc.fonte == e.fonte
    assert cc.urn.startswith("urn:lex:br:federal:lei:")
    assert len(cc.hash_fonte) == 64


def test_rn105_base_cc_artigos_sem_lacunas(base_cc: list[Dispositivo]) -> None:
    numeros = {_numero_artigo(d) for d in base_cc if d.nivel is NivelDispositivo.ARTIGO}
    assert numeros == set(range(1, max(numeros) + 1))


def test_rn105_base_cc_hierarquia_ordem_e_ids(base_cc: list[Dispositivo]) -> None:
    ids = {d.id for d in base_cc}
    assert len(ids) == len(base_cc)
    assert [d.ordem for d in base_cc] == list(range(1, len(base_cc) + 1))
    padrao = re.compile(
        r"^CC:art\d+[A-Z]*(\.(par\d+[A-Z]*|parunico|inc\d+[A-Z]*|ali[a-z][A-Z]*|item\d+[A-Z]*))*$"
    )
    for d in base_cc:
        assert padrao.match(d.id), d.id
        assert (d.pai_id is None) == (d.nivel is NivelDispositivo.ARTIGO)
        if d.pai_id:
            assert d.pai_id in ids and d.id.startswith(d.pai_id + ".")


def test_rn106_base_cc_status_coerente_com_marcacoes(base_cc: list[Dispositivo]) -> None:
    for d in base_cc:
        if re.match(r"^\(\s*revogad[oa]", d.texto, re.IGNORECASE):
            assert d.status is StatusDispositivo.REVOGADO, d.id
        if re.match(r"^\(\s*vetad[oa]\s*\)", d.texto, re.IGNORECASE):
            assert d.status is StatusDispositivo.VETADO, d.id
        if d.status is StatusDispositivo.REVOGADO:
            assert d.revogado_por, d.id
        if d.status is not StatusDispositivo.VIGENTE:
            assert d.alterado_por is None, d.id


def test_rn107_base_cc_data_so_com_norma(base_cc: list[Dispositivo]) -> None:
    for d in base_cc:
        if d.data_ultima_alteracao is not None:
            assert d.alterado_por, d.id


@pytest.mark.fonte
def test_rn109_base_reconstruida_da_fonte_e_identica(
    bruto_cc: dict[str, Any], base_cc: list[Dispositivo]
) -> None:
    (cc,) = [d for d in ler_diplomas(DIR_BASE) if d.id == "CC"]
    if hashlib.sha256(CACHE_CC.read_bytes()).hexdigest() != cc.hash_fonte:
        pytest.skip("cache mais novo que a base versionada")
    assert converter_arvore(bruto_cc, CATALOGO["CC"]).dispositivos == base_cc


@pytest.mark.fonte
def test_rn105_todo_dispositivo_da_fonte_esta_na_base_ou_no_relatorio(
    bruto_cc: dict[str, Any], base_cc: list[Dispositivo]
) -> None:
    relatorio = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    excluidos = set(relatorio["CC"]["excluidos_mp"])
    na_base = {d.id_fonte: d for d in base_cc}
    vistos = 0
    for no in nos_da_fonte(bruto_cc):
        tipo = str((no.get("legislationType") or {}).get("@id", "")).rsplit(":", 1)[-1]
        if tipo not in NIVEIS:
            continue
        vistos += 1
        assert (id_fonte(no) in na_base) != (id_fonte(no) in excluidos), id_fonte(no)
    assert vistos == len(na_base) + len(excluidos)


@pytest.mark.fonte
def test_exclusao_de_mp_na_base_nao_remove_dispositivo_vigente(
    bruto_cc: dict[str, Any], base_cc: list[Dispositivo]
) -> None:
    """Cada nó de MP excluído foi suprimido na fonte e, se o texto não diz "(Suprimido)",
    há na base um nó equivalente vindo da lei de conversão."""
    relatorio = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    excluidos = set(relatorio["CC"]["excluidos_mp"])
    bases_na_base = {d.id_fonte.split(",")[0] for d in base_cc}
    for no in nos_da_fonte(bruto_cc):
        if id_fonte(no) not in excluidos:
            continue
        vigente = [v for v in versoes(no) if v.get("legislationLegalForce") != "NotInForce"]
        assert ",mpv-" in id_fonte(no)
        assert "Suppression" in vigente[-1]["legislationType"], id_fonte(no)
        texto = limpar_texto(str(vigente[-1].get("text") or ""))
        assert (
            texto.startswith("(Suprimid")
            or not texto
            or id_fonte(no).split(",")[0] in bases_na_base
        )
