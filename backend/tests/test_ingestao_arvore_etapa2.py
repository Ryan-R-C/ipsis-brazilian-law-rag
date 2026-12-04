"""Casos do CPC, da CF e da LGPD no adaptador da árvore (RN-103, RN-106 e RN-107 v1.3).

Textos, normas e datas esperados são lidos dos recortes da fonte (RN-806), nunca digitados.
Casos sintéticos usam marcadores ("texto sintético", "Norma sintética"), sem texto de lei.
"""

import json
import re
from datetime import date
from typing import Any

import pytest

from ipsis.domain import BlocoAlteracao, Dispositivo, StatusDispositivo
from ipsis.ingestion.arvore_normas import conferir_metadados, converter_arvore, limpar_texto
from ipsis.ingestion.catalogo import CATALOGO
from ipsis.ingestion.common import ResultadoConversao
from tests.conftest import FIXTURES, no_da_fonte, versoes
from tests.test_ingestao_arvore import (
    _artigo,
    _arvore_sintetica,
    _caput,
    _erros_de,
    _tipo,
    _versao,
)

CC = CATALOGO["CC"]


def _recorte(diploma_id: str) -> dict[str, Any]:
    dados: dict[str, Any] = json.loads(
        (FIXTURES / f"recorte_{diploma_id}.json").read_text(encoding="utf-8")
    )
    return dados


@pytest.fixture(scope="module")
def recortes() -> dict[str, dict[str, Any]]:
    return {d: _recorte(d) for d in ("CPC", "CF", "LGPD")}


@pytest.fixture(scope="module")
def resultados(recortes: dict[str, dict[str, Any]]) -> dict[str, ResultadoConversao]:
    return {d: converter_arvore(r, CATALOGO[d]) for d, r in recortes.items()}


@pytest.fixture(scope="module")
def por_id(resultados: dict[str, ResultadoConversao]) -> dict[str, Dispositivo]:
    return {d.id: d for r in resultados.values() for d in r.dispositivos}


def _versao_do_tipo(arvore: dict[str, Any], id_fonte: str, tipo: str) -> dict[str, Any]:
    (v,) = [v for v in versoes(no_da_fonte(arvore, id_fonte)) if tipo in v["legislationType"]]
    return v


def _norma_e_data(versao: dict[str, Any]) -> tuple[str, date]:
    """Nome e data da norma de uma versão, lidos da URN que a fonte traz."""
    consolida = versao["legislationConsolidates"]
    m = re.search(r"urn:lex:[^@!&]*?:(\d{4}-\d{2}-\d{2});", consolida["@id"])
    assert m
    return consolida["name"], date.fromisoformat(m.group(1))


# --- RN-103 ----------------------------------------------------------------------------------


@pytest.mark.parametrize("diploma_id", ["CPC", "CF", "LGPD"])
def test_rn103_metadados_cpc_cf_lgpd_conferem(
    diploma_id: str, recortes: dict[str, dict[str, Any]], resultados: dict[str, ResultadoConversao]
) -> None:
    meta = resultados[diploma_id].metadados
    conferir_metadados(meta, CATALOGO[diploma_id])
    assert meta.urn == recortes[diploma_id]["legislationIdentifier"]


@pytest.mark.parametrize("diploma_id", ["CPC", "CF", "LGPD"])
def test_rn105_recortes_sem_erros(
    diploma_id: str, resultados: dict[str, ResultadoConversao]
) -> None:
    assert resultados[diploma_id].relatorio.erros == []


# --- Tipos de versão --------------------------------------------------------------------------


def test_rn503_ingestao_recusa_tipo_de_versao_desconhecido() -> None:
    caput = _caput(
        "art1_cpt",
        [
            _versao("Original_Version", "texto sintético", vigente=False),
            _versao("Tipo_Sintetico_Version", "texto sintético novo", norma="Norma sintética"),
        ],
    )
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [caput])), CC)
    assert r.dispositivos == []
    assert _erros_de(r, "art1_cpt")


def test_rn107_historico_com_versao_que_nao_da_redacao_vira_erro() -> None:
    """Andando para trás a partir da vigente, uma revogação antes de achar a redação."""
    caput = _caput(
        "art1_cpt",
        [
            _versao("Original_Version", "texto sintético", vigente=False),
            _versao("Repeal_Version", "(Revogado)", norma="Norma sintética", vigente=False),
            _versao("Renumbering_Version", "texto sintético", norma="Norma sintética"),
        ],
    )
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [caput])), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")


# --- RN-106: supressão ----------------------------------------------------------------------


def test_rn106_supressao_por_emenda_e_revogado_com_a_norma(
    recortes: dict[str, dict[str, Any]],
    resultados: dict[str, ResultadoConversao],
    por_id: dict[str, Dispositivo],
) -> None:
    d = por_id["CF:art40.inc1"]
    supressao = _versao_do_tipo(recortes["CF"], "art40_cpt_inc1", "Suppression_Version")
    assert d.status is StatusDispositivo.REVOGADO
    assert d.revogado_por == supressao["legislationConsolidates"]["name"]
    assert "art40_cpt_inc1" in resultados["CF"].relatorio.supressoes_fora_de_mp


def test_rn106_supressao_por_lei_e_revogado_com_a_norma(
    recortes: dict[str, dict[str, Any]], por_id: dict[str, Dispositivo]
) -> None:
    d = por_id["CPC:art1042.par1.inc2.alia"]
    supressao = _versao_do_tipo(recortes["CPC"], d.id_fonte, "Suppression_Version")
    assert d.status is StatusDispositivo.REVOGADO
    assert d.revogado_por == supressao["legislationConsolidates"]["name"]


def test_rn106_supressao_de_aplicabilidade_mantem_vigente(
    recortes: dict[str, dict[str, Any]], por_id: dict[str, Dispositivo]
) -> None:
    d = por_id["CPC:art833.inc10"]
    vigente = _versao_do_tipo(recortes["CPC"], d.id_fonte, "Applicability_Suppression_Version")
    assert d.status is StatusDispositivo.VIGENTE
    assert d.texto == limpar_texto(vigente["text"])
    assert d.alterado_por is None  # a supressão de aplicabilidade não dá redação


# --- RN-106 e RN-107: deslocamento -----------------------------------------------------------


def test_rn106_deslocado_fica_so_na_posicao_nova_e_e_contado(
    resultados: dict[str, ResultadoConversao], por_id: dict[str, Dispositivo]
) -> None:
    rel = resultados["CF"].relatorio
    assert por_id["CF:art134"].id_fonte == "art134,emc-80-2014-06-04"
    assert por_id["CF:art135"].id_fonte == "art135,emc-80-2014-06-04"
    assert {"art134", "art134_par1u", "art135"} <= set(rel.deslocados)
    assert all("," not in i or ",emc-80" not in i for i in rel.deslocados)
    ids_fonte = {d.id_fonte for d in resultados["CF"].dispositivos}
    assert not ids_fonte & set(rel.deslocados)


def test_rn107_deslocamento_nao_conta_como_alteracao_e_mantem_historico(
    recortes: dict[str, dict[str, Any]], por_id: dict[str, Dispositivo]
) -> None:
    cf = recortes["CF"]
    # § 2º foi incluído por emenda anterior ao deslocamento: vale a inclusão, não o deslocamento.
    norma, data = _norma_e_data(
        _versao_do_tipo(cf, "art134_par2,emc-45-2004-12-08", "Insertion_Version")
    )
    par2 = por_id["CF:art134.par2"]
    assert (par2.alterado_por, par2.data_ultima_alteracao) == (norma, data)
    # § 1º: original renumerado antes do deslocamento; nenhum dos dois dá redação.
    par1 = por_id["CF:art134.par1"]
    assert par1.alterado_por is None and par1.data_ultima_alteracao is None
    # Caput do art. 135: redação dada antes do deslocamento, guardada no nó antigo.
    norma, data = _norma_e_data(_versao_do_tipo(cf, "art135_cpt", "Text_Change_Version"))
    art135 = por_id["CF:art135"]
    assert (art135.alterado_por, art135.data_ultima_alteracao) == (norma, data)


def _deslocamento_sintetico(texto_novo: str) -> dict[str, Any]:
    antigo = _artigo(
        "art2",
        [
            _caput(
                "art2_cpt",
                [
                    _versao("Original_Version", "texto sintético", vigente=False),
                    _versao(
                        "Suppression_By_Moviment_Version",
                        "(Reposicionado)",
                        norma="Norma sintética",
                    ),
                ],
            )
        ],
        versoes_artigo=[
            _versao("Original_Version", "", nome="Art. 2º", vigente=False),
            _versao("Suppression_By_Moviment_Version", "", nome="Art. 2º", norma="Norma sintética"),
        ],
    )
    novo = _artigo(
        "art2,emc-1-2020-01-01",
        [
            _caput(
                "art2_cpt,emc-1-2020-01-01",
                [_versao("Insertion_By_Moviment_Version", texto_novo, norma="Norma sintética")],
            )
        ],
        versoes_artigo=[
            _versao("Insertion_By_Moviment_Version", "", nome="Art. 2º", norma="Norma sintética")
        ],
    )
    return _arvore_sintetica(antigo, novo)


def test_rn106_deslocamento_sintetico_sem_alteracao() -> None:
    r = converter_arvore(_deslocamento_sintetico("texto sintético"), CC)
    assert r.relatorio.erros == []
    (d,) = r.dispositivos
    assert (d.id, d.id_fonte, d.alterado_por) == ("CC:art2", "art2,emc-1-2020-01-01", None)
    assert r.relatorio.deslocados == ["art2"]


def test_rn106_deslocamento_com_texto_diferente_vira_erro() -> None:
    r = converter_arvore(_deslocamento_sintetico("texto sintético diferente"), CC)
    assert r.dispositivos == []
    assert _erros_de(r, "art2_cpt,emc-1-2020-01-01")


def test_rn106_deslocamento_sem_posicao_anterior_vira_erro() -> None:
    arvore = _deslocamento_sintetico("texto sintético")
    del arvore["hasPart"]["hasPart"][0]  # some o nó antigo
    r = converter_arvore(arvore, CC)
    assert r.dispositivos == [] and r.relatorio.erros


def test_rn106_posicao_antiga_com_descendente_nao_deslocado_vira_erro() -> None:
    arvore = _deslocamento_sintetico("texto sintético")
    antigo = arvore["hasPart"]["hasPart"][0]
    antigo["hasPart"].append(
        {
            "legislationIdentifier": "x!art2_par1",
            "legislationType": _tipo("paragrafo"),
            "workExample": [_versao("Original_Version", "texto sintético", nome="§ 1º")],
        }
    )
    r = converter_arvore(arvore, CC)
    assert _erros_de(r, "art2")
    assert r.relatorio.deslocados == []


# --- RN-106: MP repetida pela lei de conversão --------------------------------------------------


def test_rn106_mp_repetida_pela_lei_de_conversao_fica_uma_vez(
    recortes: dict[str, dict[str, Any]],
    resultados: dict[str, ResultadoConversao],
    por_id: dict[str, Dispositivo],
) -> None:
    d = por_id["LGPD:art55C.inc5B"]
    assert ",lei-" in d.id_fonte
    repetidas = resultados["LGPD"].relatorio.mp_repetidas_pela_lei
    assert len(repetidas) == 1 and ",mpv-" in repetidas[0]
    assert repetidas[0].split(",")[0] == d.id_fonte.split(",")[0]
    norma, data = _norma_e_data(_versao_do_tipo(recortes["LGPD"], d.id_fonte, "Insertion_Version"))
    assert (d.alterado_por, d.data_ultima_alteracao) == (norma, data)


def _mp_e_lei(texto_mp: str) -> dict[str, Any]:
    caput = _caput(
        "art1_cpt",
        [_versao("Original_Version", "texto sintético")],
        filhos=[
            {
                "legislationIdentifier": "x!art1_cpt_inc1-1,mpv-1-2020-01-01",
                "legislationType": _tipo("inciso"),
                "workExample": [
                    _versao("Insertion_Version", texto_mp, nome="I-A –", norma="MP sintética")
                ],
            },
            {
                "legislationIdentifier": "x!art1_cpt_inc1-1,lei-2-2020-06-01",
                "legislationType": _tipo("inciso"),
                "workExample": [
                    _versao(
                        "Insertion_Version", "texto sintético", nome="I-A –", norma="Lei sintética"
                    )
                ],
            },
        ],
    )
    return _arvore_sintetica(_artigo("art1", [caput]))


def test_rn106_mp_repetida_sintetica_fica_a_da_lei() -> None:
    r = converter_arvore(_mp_e_lei("texto sintético"), CC)
    assert r.relatorio.erros == []
    inc = {d.id: d for d in r.dispositivos}["CC:art1.inc1A"]
    assert inc.id_fonte == "art1_cpt_inc1-1,lei-2-2020-06-01"
    assert inc.alterado_por == "Lei sintética"
    assert r.relatorio.mp_repetidas_pela_lei == ["art1_cpt_inc1-1,mpv-1-2020-01-01"]


def test_rn106_mp_repetida_com_texto_diferente_vira_erro() -> None:
    r = converter_arvore(_mp_e_lei("texto sintético da MP"), CC)
    assert _erros_de(r, "art1_cpt_inc1-1,mpv-1-2020-01-01")
    assert r.relatorio.mp_repetidas_pela_lei == []


# --- RN-107: veto rejeitado e retificação -----------------------------------------------------


def test_rn107_veto_rejeitado_vale_a_lei_vetada(
    recortes: dict[str, dict[str, Any]], por_id: dict[str, Dispositivo]
) -> None:
    lgpd = recortes["LGPD"]
    id_inc10 = "art52_cpt_inc10,lei-13853-2019-07-08"
    norma, data = _norma_e_data(_versao_do_tipo(lgpd, id_inc10, "Insertion_Version"))
    rejeitado = _versao_do_tipo(lgpd, id_inc10, "Rejected_Veto_Version")
    for id_ in ("LGPD:art52.inc10", "LGPD:art52.par3"):
        d = por_id[id_]
        assert d.status is StatusDispositivo.VIGENTE, id_
        assert (d.alterado_por, d.data_ultima_alteracao) == (norma, data), id_
    assert por_id["LGPD:art52.inc10"].texto == limpar_texto(rejeitado["text"])


def test_rn107_veto_rejeitado_sem_lei_identificavel_vira_erro() -> None:
    caput = _caput(
        "art1_cpt",
        [
            _versao("Original_Version", "texto sintético", vigente=False),
            _versao("Rejected_Veto_Version", "texto sintético novo", norma="Norma sintética"),
        ],
    )
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [caput])), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")


def test_rn107_retificacao_vale_a_norma_retificada(
    recortes: dict[str, dict[str, Any]], por_id: dict[str, Dispositivo]
) -> None:
    cf = recortes["CF"]
    norma, data = _norma_e_data(_versao_do_tipo(cf, "art7_cpt_inc29", "Text_Change_Version"))
    retificada = _versao_do_tipo(cf, "art7_cpt_inc29", "Text_Rectification_Version")
    d = por_id["CF:art7.inc29"]
    assert d.texto == limpar_texto(retificada["text"])
    assert (d.alterado_por, d.data_ultima_alteracao) == (norma, data)


def test_rn107_retificacao_sem_norma_identificavel_vira_erro() -> None:
    caput = _caput(
        "art1_cpt",
        [
            _versao("Original_Version", "texto sintético", vigente=False),
            _versao("Text_Rectification_Version", "texto sintético novo", norma="Norma sintética"),
        ],
    )
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [caput])), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")


# --- RN-105 v1.4: texto de outra norma em bloco de alteração ---------------------------------


def _bloco_sintetico(versoes_inc: list[dict[str, Any]]) -> dict[str, Any]:
    inciso = {
        "legislationIdentifier": "x!art2_cpt_alt1_art7_cpt_inc1",
        "legislationType": _tipo("inciso"),
        "workExample": versoes_inc,
    }
    bloco = {
        "legislationIdentifier": "x!art2_cpt_alt1",
        "legislationType": _tipo("bloco.de.alteracao"),
        "hasPart": [
            _artigo(
                "art2_cpt_alt1_art7",
                [
                    _caput(
                        "art2_cpt_alt1_art7_cpt",
                        [_versao("Original_Version", "texto sintético do caput")],
                        filhos=[inciso],
                    )
                ],
                nome="Art. 7º",
            )
        ],
    }
    caput = _caput("art2_cpt", [_versao("Original_Version", "texto sintético")], filhos=[bloco])
    return _arvore_sintetica(_artigo("art2", [caput], nome="Art. 2º"))


def test_rn105_bloco_de_alteracao_fica_fora_e_guardado_a_parte() -> None:
    r = converter_arvore(
        _bloco_sintetico([_versao("Original_Version", "texto sintético do inciso", nome="I –")]),
        CC,
    )
    assert [d.id for d in r.dispositivos] == ["CC:art2"]
    assert r.dispositivos[0].texto == "texto sintético"
    assert r.relatorio.em_blocos_de_alteracao == [
        "art2_cpt_alt1_art7",
        "art2_cpt_alt1_art7_cpt_inc1",
    ]
    assert r.relatorio.erros == []
    assert r.blocos == [
        BlocoAlteracao(
            diploma_id="CC",
            dispositivo_id="CC:art2",
            id_fonte="art2_cpt_alt1",
            texto="texto sintético do caput texto sintético do inciso",
        )
    ]


def test_rn105_bloco_de_alteracao_com_versao_indefinida_vira_erro() -> None:
    duas_vigentes = [
        _versao("Original_Version", "texto sintético", nome="I –"),
        _versao("Text_Change_Version", "outro texto sintético", nome="I –"),
    ]
    r = converter_arvore(_bloco_sintetico(duas_vigentes), CC)
    assert _erros_de(r, "art2_cpt_alt1_art7_cpt_inc1")
    assert r.blocos == []


def test_rn105_bloco_com_tipo_de_no_desconhecido_vira_erro() -> None:
    arvore = _bloco_sintetico([_versao("Original_Version", "texto sintético", nome="I –")])
    bloco = arvore["hasPart"]["hasPart"][0]["hasPart"][0]["hasPart"][0]
    bloco["hasPart"].append(
        {
            "legislationIdentifier": "x!art2_cpt_alt1_tipo1",
            "legislationType": _tipo("tipo.sintetico"),
            "workExample": [_versao("Original_Version", "texto sintético")],
        }
    )
    r = converter_arvore(arvore, CC)
    assert r.blocos == [] and _erros_de(r, "art2_cpt_alt1_tipo1")


def test_rn105_omissis_no_bloco_e_ignorado_e_bloco_vazio_vira_erro() -> None:
    arvore = _bloco_sintetico([_versao("Original_Version", "texto sintético", nome="I –")])
    bloco = arvore["hasPart"]["hasPart"][0]["hasPart"][0]["hasPart"][0]
    omissis = {"legislationIdentifier": "x!art2_cpt_alt1_omi1", "legislationType": _tipo("omissis")}
    bloco["hasPart"].append(omissis)
    r = converter_arvore(arvore, CC)
    assert r.relatorio.erros == [] and len(r.blocos) == 1

    bloco["hasPart"] = [omissis]
    r = converter_arvore(arvore, CC)
    assert r.blocos == [] and _erros_de(r, "art2_cpt_alt1")


# --- Ajustes da revisão (01/12/2026) ----------------------------------------------------------


def test_rn106_posicao_antiga_sem_posicao_nova_vira_erro() -> None:
    """O nó antigo só sai da base se houver exatamente um nó novo deslocado na mesma posição."""
    arvore = _deslocamento_sintetico("texto sintético")
    del arvore["hasPart"]["hasPart"][1]  # some o nó novo
    r = converter_arvore(arvore, CC)
    assert _erros_de(r, "art2")
    assert r.relatorio.deslocados == []


def test_rn107_alteracao_indireta_conta_como_alteracao(recorte_cc: dict[str, Any]) -> None:
    r = converter_arvore(recorte_cc, CC)
    d = {x.id: x for x in r.dispositivos}["CC:art44.inc3"]
    norma, data = _norma_e_data(
        _versao_do_tipo(recorte_cc, "art44_cpt_inc3", "Text_Indirect_Change_Version")
    )
    assert (d.alterado_por, d.data_ultima_alteracao) == (norma, data)


@pytest.mark.parametrize("tipo", ["Text_Rectification_Version", "Rejected_Veto_Version"])
def test_rn107_norma_alteradora_igual_ao_proprio_diploma_vira_erro(tipo: str) -> None:
    """Retificação ou veto rejeitado do próprio diploma: a RN-107 não diz o que fazer."""
    proprio = f"Lei nº 10.406 de {CC.data:%d/%m/%Y}"
    nome = (
        f"Retificação à {proprio}"
        if "Rectification" in tipo
        else f"Publicação de Veto Rejeitado da {proprio}"
    )
    caput = _caput(
        "art1_cpt",
        [
            _versao("Original_Version", "texto sintético", vigente=False),
            _versao(tipo, "texto sintético novo", norma=nome),
        ],
    )
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [caput])), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")


def test_rn101_mais_de_um_articulado_vira_erro() -> None:
    """A CF só entra com o articulado principal; o ADCT está fora (seção 13)."""
    arvore = _arvore_sintetica(
        _artigo("art1", [_caput("art1_cpt", [_versao("Original_Version", "texto sintético")])])
    )
    articulacao = arvore["hasPart"]
    arvore["hasPart"] = [
        {
            "legislationIdentifier": f"x!componente{i}",
            "legislationType": _tipo("componente.autonomo.articulado"),
            "hasPart": [articulacao],
        }
        for i in (1, 2)
    ]
    r = converter_arvore(arvore, CC)
    assert any("articulado" in e for e in r.relatorio.erros)
