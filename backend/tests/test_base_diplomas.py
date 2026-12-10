"""A base versionada confere com a estrutura da fonte (RN-101 a RN-109, RN-303).

Vale para todos os diplomas do catálogo. Os testes marcados `fonte` comparam com o bruto em
cache (`dados/cache/<ID>.json`) e são pulados quando o cache não existe (por exemplo, no CI
antes da ingestão).
"""

import hashlib
import json
import re
from typing import Any

import pytest

from ipsis.base.files import read_amendment_blocks, read_provisions, read_statutes
from ipsis.domain import Provision, ProvisionLevel, ProvisionStatus
from ipsis.ingestion.arvore_normas import NIVEIS, converter_arvore, limpar_texto
from ipsis.ingestion.catalogo import CATALOGO
from tests.conftest import DIR_BASE, DIR_CACHE, id_fonte, nos_da_fonte, versoes

DIPLOMAS = sorted(CATALOGO)


@pytest.fixture(scope="module", params=DIPLOMAS)
def diploma_id(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture(scope="module")
def base(diploma_id: str) -> list[Provision]:
    dispositivos = read_provisions(DIR_BASE, diploma_id)
    assert dispositivos, f"dados/base/{diploma_id}.jsonl ausente: rode a ingestão"
    return dispositivos


@pytest.fixture(scope="module")
def bruto(diploma_id: str) -> dict[str, Any]:
    cache = DIR_CACHE / f"{diploma_id}.json"
    if not cache.exists():
        pytest.skip(f"cache da fonte ausente (rode a ingestão de {diploma_id})")
    dados: dict[str, Any] = json.loads(cache.read_text(encoding="utf-8"))
    return dados


@pytest.fixture(scope="module")
def relatorio(diploma_id: str) -> dict[str, Any]:
    todos = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    dados: dict[str, Any] = todos[diploma_id]
    return dados


def _numero_artigo(d: Provision) -> int:
    m = re.match(rf"^{d.statute_id}:art(\d+)[A-Z]*$", d.id)
    assert m, d.id
    return int(m.group(1))


def test_rn101_rn104_diploma_registrado_com_fonte_oficial(diploma_id: str) -> None:
    (diploma,) = [d for d in read_statutes(DIR_BASE) if d.id == diploma_id]
    e = CATALOGO[diploma_id]
    assert (diploma.type, diploma.number, diploma.enacted_on, diploma.repealed) == (
        e.tipo,
        e.numero,
        e.data,
        e.revogado,
    )
    assert diploma.name == e.nome
    assert diploma.url == e.url and diploma.source == e.fonte
    assert diploma.urn.startswith("urn:lex:br:federal:")
    assert len(diploma.source_hash) == 64


def test_rn101_base_tem_exatamente_os_diplomas_do_catalogo() -> None:
    assert sorted(d.id for d in read_statutes(DIR_BASE)) == DIPLOMAS


def test_rn105_base_artigos_sem_lacunas(base: list[Provision]) -> None:
    """Lacuna só se a fonte não traz o artigo nem como revogado, e o relatório a registra."""
    numeros = {_numero_artigo(d) for d in base if d.level is ProvisionLevel.ARTICLE}
    relatorio = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text(encoding="utf-8"))
    ausentes = set(relatorio[base[0].statute_id].get("artigos_ausentes", []))
    assert numeros | ausentes == set(range(1, max(numeros) + 1))
    assert not numeros & ausentes


def test_rn105_base_hierarquia_ordem_e_ids(base: list[Provision]) -> None:
    ids = {d.id for d in base}
    assert len(ids) == len(base)
    assert [d.order for d in base] == list(range(1, len(base) + 1))
    padrao = re.compile(
        rf"^{base[0].statute_id}:art\d+[A-Z]*(\.(par\d+[A-Z]*|parunico|inc\d+[A-Z]*|ali[a-z][A-Z]*|item\d+[A-Z]*))*$"
    )
    for d in base:
        assert padrao.match(d.id), d.id
        assert (d.parent_id is None) == (d.level is ProvisionLevel.ARTICLE)
        if d.parent_id:
            assert d.parent_id in ids and d.id.startswith(d.parent_id + ".")


def test_rn106_base_status_coerente_com_marcacoes(base: list[Provision]) -> None:
    for d in base:
        if re.match(r"^\(\s*revogad[oa]", d.text, re.IGNORECASE):
            assert d.status is ProvisionStatus.REPEALED, d.id
        if re.match(r"^\(\s*vetad[oa]\s*\)", d.text, re.IGNORECASE):
            assert d.status is ProvisionStatus.VETOED, d.id
        if d.status is ProvisionStatus.REPEALED:
            assert d.repealed_by, d.id
        if d.status is not ProvisionStatus.IN_FORCE:
            assert d.amended_by is None, d.id


def test_rn107_base_data_so_com_norma(base: list[Provision]) -> None:
    for d in base:
        if d.last_amended_on is not None:
            assert d.amended_by, d.id


@pytest.mark.fonte
def test_rn109_base_reconstruida_da_fonte_e_identica(
    bruto: dict[str, Any], base: list[Provision]
) -> None:
    diploma_id = base[0].statute_id
    (diploma,) = [d for d in read_statutes(DIR_BASE) if d.id == diploma_id]
    cache = DIR_CACHE / f"{diploma_id}.json"
    if hashlib.sha256(cache.read_bytes()).hexdigest() != diploma.source_hash:
        pytest.skip("cache mais novo que a base versionada")
    assert converter_arvore(bruto, CATALOGO[diploma_id]).dispositivos == base


@pytest.mark.fonte
def test_rn105_todo_dispositivo_da_fonte_esta_na_base_ou_no_relatorio(
    bruto: dict[str, Any], base: list[Provision], relatorio: dict[str, Any]
) -> None:
    excluidos = {
        *relatorio["excluidos_mp"],
        *relatorio["deslocados"],
        *relatorio["mp_repetidas_pela_lei"],
        *relatorio["em_blocos_de_alteracao"],
    }
    na_base = {d.source_id: d for d in base}
    vistos = 0
    for no in nos_da_fonte(bruto):
        tipo = str((no.get("legislationType") or {}).get("@id", "")).rsplit(":", 1)[-1]
        if tipo not in NIVEIS:
            continue
        vistos += 1
        assert (id_fonte(no) in na_base) != (id_fonte(no) in excluidos), id_fonte(no)
    assert vistos == len(na_base) + len(excluidos)


@pytest.mark.fonte
def test_rn105_exclusao_de_mp_na_base_nao_remove_dispositivo_vigente(
    bruto: dict[str, Any], base: list[Provision], relatorio: dict[str, Any]
) -> None:
    """Cada nó de MP excluído foi suprimido na fonte e, se o texto não diz "(Suprimido)",
    há na base um nó equivalente vindo da lei de conversão."""
    excluidos = set(relatorio["excluidos_mp"])
    bases_na_base = {d.source_id.split(",")[0] for d in base}
    for no in nos_da_fonte(bruto):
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


def _chave(id_fonte_: str) -> str:
    return re.sub(r",[^_]*", "", id_fonte_)


@pytest.mark.fonte
def test_rn106_deslocado_e_mp_repetida_tem_equivalente_vigente_na_base(
    bruto: dict[str, Any], base: list[Provision], relatorio: dict[str, Any]
) -> None:
    """RN-106 v1.3: o que sai da base por deslocamento ou por repetição da MP na lei de
    conversão tem, na base, um dispositivo na mesma posição da fonte."""
    por_chave = {_chave(d.source_id): d for d in base}
    for id_ in [*relatorio["deslocados"], *relatorio["mp_repetidas_pela_lei"]]:
        equivalente = por_chave.get(_chave(id_))
        assert equivalente is not None, id_
        assert equivalente.source_id != id_
        assert equivalente.status is ProvisionStatus.IN_FORCE, id_
    for no in nos_da_fonte(bruto):
        if id_fonte(no) in relatorio["mp_repetidas_pela_lei"]:
            (vigente,) = [v for v in versoes(no) if v.get("legislationLegalForce") != "NotInForce"]
            texto = limpar_texto(str(vigente.get("text") or ""))
            assert por_chave[_chave(id_fonte(no))].text == texto


def test_rn105_blocos_de_alteracao_ligados_a_dispositivo_da_base(
    diploma_id: str, base: list[Provision], relatorio: dict[str, Any]
) -> None:
    ids = {d.id for d in base}
    blocos = read_amendment_blocks(DIR_BASE, diploma_id)
    for b in blocos:
        assert b.statute_id == diploma_id
        assert b.provision_id in ids, b.source_id
        assert b.text, b.source_id
    # Há bloco exatamente quando o relatório conta dispositivos em blocos.
    assert bool(blocos) == bool(relatorio["em_blocos_de_alteracao"])


def test_rn105_bloco_do_cpc_reproduz_texto_vigente_do_cc() -> None:
    """Caso que motivou o bloqueio da RN-402 (v1.4): o art. 1.068 do CPC reproduz a nova redação
    de artigos do CC. Os textos vêm da base, não são digitados."""
    cc = {d.id: d for d in read_provisions(DIR_BASE, "CC")}
    (bloco,) = [
        b for b in read_amendment_blocks(DIR_BASE, "CPC") if b.provision_id == "CPC:art1068"
    ]
    for id_cc in ("CC:art274", "CC:art2027"):
        assert cc[id_cc].text in bloco.text
        assert cc[id_cc].status is ProvisionStatus.IN_FORCE
