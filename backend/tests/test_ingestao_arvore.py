"""Adaptador da árvore do normas.leg.br (RN-103 a RN-108, RN-303).

Textos, normas e datas esperados são lidos do recorte da fonte (RN-806), nunca digitados.
Casos sintéticos usam marcadores ("texto sintético", "Norma sintética"), sem texto de lei.
Decisões de ingestão de 30/11/2026 estão descritas no módulo `ipsis.ingestion.arvore_normas`.
"""

import copy
import re
from datetime import date
from typing import Any

import pytest

from ipsis.domain import Dispositivo, NivelDispositivo, StatusDispositivo, TipoDiploma
from ipsis.ingestion.arvore_normas import conferir_metadados, converter_arvore
from ipsis.ingestion.catalogo import CATALOGO
from ipsis.ingestion.common import MetadadosDivergentes, ResultadoConversao
from tests.conftest import no_da_fonte, versoes

CC = CATALOGO["CC"]


@pytest.fixture(scope="module")
def resultado(recorte_cc: dict[str, Any]) -> ResultadoConversao:
    return converter_arvore(recorte_cc, CC)


@pytest.fixture(scope="module")
def por_id(resultado: ResultadoConversao) -> dict[str, Dispositivo]:
    return {d.id: d for d in resultado.dispositivos}


def _vigente(arvore: dict[str, Any], id_fonte: str) -> dict[str, Any]:
    vs = [
        v
        for v in versoes(no_da_fonte(arvore, id_fonte))
        if "Court_Decision" not in v["legislationType"]
    ]
    vigente = [v for v in vs if v.get("legislationLegalForce") != "NotInForce"]
    return vigente[0] if vigente else vs[-1]


def texto_vigente_da_fonte(arvore: dict[str, Any], id_fonte: str) -> str:
    return str(_vigente(arvore, id_fonte)["text"])


def norma_vigente_da_fonte(arvore: dict[str, Any], id_fonte: str) -> tuple[str, date]:
    """Norma (nome, ou URN quando a fonte não traz nome) e data, lidas da versão vigente."""
    consolida = _vigente(arvore, id_fonte)["legislationConsolidates"]
    m = re.search(r"(urn:lex:[^@!&]+)", consolida["@id"])
    assert m
    data = re.search(r":(\d{4}-\d{2}-\d{2});", m.group(1))
    assert data
    return consolida.get("name") or m.group(1), date.fromisoformat(data.group(1))


def _erros_de(resultado: ResultadoConversao, id_fonte: str) -> list[str]:
    return [e for e in resultado.relatorio.erros if e.startswith(id_fonte + ":")]


# --- RN-103: metadados ---------------------------------------------------------------------


def test_rn103_metadados_conferem_com_catalogo(resultado: ResultadoConversao) -> None:
    m = resultado.metadados
    assert (m.tipo, m.numero, m.data, m.revogado) == (CC.tipo, CC.numero, CC.data, CC.revogado)
    assert m.tipo is TipoDiploma.LEI
    conferir_metadados(m, CC)  # não levanta


@pytest.mark.parametrize(
    ("chave", "valor"),
    [
        ("legislationIdentifier", "urn:lex:br:federal:lei:2002-01-10;10407"),
        ("legislationDate", "2002-01-11"),
        (
            "legislationType",
            {"@id": "https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.norma:decreto.lei"},
        ),
        ("legislationLegalForce", "NotInForce"),
    ],
)
def test_rn103_metadados_divergentes_interrompe_ingestao(
    recorte_cc: dict[str, Any], chave: str, valor: Any
) -> None:
    alterado = copy.deepcopy(recorte_cc)
    alterado[chave] = valor
    with pytest.raises(MetadadosDivergentes):
        conferir_metadados(converter_arvore(alterado, CC).metadados, CC)


def test_rn103_urn_vem_da_fonte(recorte_cc: dict[str, Any], resultado: ResultadoConversao) -> None:
    assert resultado.metadados.urn == recorte_cc["legislationIdentifier"]
    alterado = copy.deepcopy(recorte_cc)
    alterado["legislationIdentifier"] += "@marcador-de-teste"
    assert converter_arvore(alterado, CC).metadados.urn.endswith("@marcador-de-teste")


# --- RN-105 e RN-303: estrutura e IDs ------------------------------------------------------


def test_rn105_hierarquia_ordem_e_ids_unicos(resultado: ResultadoConversao) -> None:
    ids = [d.id for d in resultado.dispositivos]
    assert len(ids) == len(set(ids))
    assert [d.ordem for d in resultado.dispositivos] == list(range(1, len(ids) + 1))
    vistos: set[str] = set()
    for d in resultado.dispositivos:
        assert d.diploma_id == "CC" and d.id.startswith("CC:")
        if d.nivel is NivelDispositivo.ARTIGO:
            assert d.pai_id is None
        else:
            assert d.pai_id in vistos  # o pai vem antes, na ordem do documento
            assert d.id.startswith(d.pai_id + ".")
        vistos.add(d.id)


def test_rn303_caput_sem_no_proprio_e_incisos_no_artigo(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    assert not any(".cpt" in i for i in por_id)
    assert por_id["CC:art3"].texto == texto_vigente_da_fonte(recorte_cc, "art3_cpt")
    assert por_id["CC:art3.inc1"].pai_id == "CC:art3"
    assert por_id["CC:art3.inc1"].nivel is NivelDispositivo.INCISO


def test_rn303_rotulo_vigente_define_id_em_renumeracao(por_id: dict[str, Dispositivo]) -> None:
    # Na fonte, o nó "art44_par1u" tem versão de renumeração para § 1º.
    assert por_id["CC:art44.par1"].id_fonte == "art44_par1u"
    assert "CC:art44.parunico" not in por_id


def test_rn303_rotulo_diferente_do_id_da_fonte_sem_renumeracao_vira_erro() -> None:
    inc = {
        "legislationIdentifier": "x!art1_cpt_inc2",
        "legislationType": _tipo("inciso"),
        "workExample": [_versao("Original_Version", "texto sintético", nome="III –")],
    }
    caput = _caput("art1_cpt", [_versao("Original_Version", "texto sintético")], filhos=[inc])
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [caput])), CC)
    assert [d.id for d in r.dispositivos] == ["CC:art1"]
    assert _erros_de(r, "art1_cpt_inc2")


def test_rn303_artigo_acrescido_recebe_letra(por_id: dict[str, Dispositivo]) -> None:
    assert por_id["CC:art48A"].id_fonte.startswith("art48-1")
    assert por_id["CC:art48A"].nivel is NivelDispositivo.ARTIGO


def test_rn303_paragrafo_unico(por_id: dict[str, Dispositivo]) -> None:
    assert por_id["CC:art227.parunico"].nivel is NivelDispositivo.PARAGRAFO


def test_rn303_rotulo_ausente_usa_o_ultimo_rotulo_da_fonte_e_e_contado() -> None:
    inc = {
        "legislationIdentifier": "x!art1_cpt_inc2",
        "legislationType": _tipo("inciso"),
        "workExample": [
            _versao("Original_Version", "texto sintético", nome="II –", vigente=False),
            _versao("Reinsertion_Version", "texto sintético novo", norma="Norma sintética"),
        ],
    }
    caput = _caput("art1_cpt", [_versao("Original_Version", "texto sintético")], filhos=[inc])
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [caput])), CC)
    d = {x.id: x for x in r.dispositivos}["CC:art1.inc2"]
    assert d.rotulo == "II –"
    assert d.texto == "texto sintético novo"
    assert r.relatorio.rotulos_ausentes == ["art1_cpt_inc2"]


# --- Versão efetiva ------------------------------------------------------------------------


def test_rn108_versao_efetiva_ambigua_vira_erro() -> None:
    duas_vigentes = [
        _versao("Original_Version", "texto sintético"),
        _versao("Text_Change_Version", "outro"),
    ]
    r = converter_arvore(
        _arvore_sintetica(_artigo("art1", [_caput("art1_cpt", duas_vigentes)])), CC
    )
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")

    nenhuma = [_versao("Original_Version", "texto sintético", vigente=False)]
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [_caput("art1_cpt", nenhuma)])), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")


def test_rn108_so_texto_vigente(recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]) -> None:
    vs = versoes(no_da_fonte(recorte_cc, "art3_cpt"))
    assert por_id["CC:art3"].texto == texto_vigente_da_fonte(recorte_cc, "art3_cpt")
    assert por_id["CC:art3"].texto != vs[0]["text"]


# --- RN-106: status --------------------------------------------------------------------------


def test_rn106_revogado_com_revogado_por(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    inc = por_id["CC:art3.inc1"]
    assert inc.status is StatusDispositivo.REVOGADO
    assert inc.revogado_por == norma_vigente_da_fonte(recorte_cc, "art3_cpt_inc1")[0]
    assert inc.alterado_por is None


def test_rn106_vetado(por_id: dict[str, Dispositivo]) -> None:
    assert por_id["CC:art62.parunico.inc10"].status is StatusDispositivo.VETADO


def test_rn106_veto_de_alteracao_mantem_vigente(por_id: dict[str, Dispositivo]) -> None:
    art = por_id["CC:art981"]
    assert art.status is StatusDispositivo.VIGENTE
    assert art.alterado_por is None


def test_rn106_caput_revogado_com_paragrafo_vigente_e_reportado(
    resultado: ResultadoConversao, por_id: dict[str, Dispositivo]
) -> None:
    assert por_id["CC:art227"].status is StatusDispositivo.REVOGADO
    assert por_id["CC:art227.parunico"].status is StatusDispositivo.VIGENTE
    assert "CC:art227" in resultado.relatorio.revogados_com_filhos_vigentes


def test_rn106_status_do_caput_vigente_prevalece_sobre_o_do_artigo(
    recorte_cc: dict[str, Any], resultado: ResultadoConversao, por_id: dict[str, Dispositivo]
) -> None:
    # Na fonte, o nó do artigo 1.768 está revogado e o do caput, reincluído e vigente.
    # Decisão de 01/12/2026: vale sempre o status do caput vigente.
    art = por_id["CC:art1768"]
    assert art.status is StatusDispositivo.VIGENTE
    assert art.revogado_por is None
    assert art.texto == texto_vigente_da_fonte(recorte_cc, "art1768_cpt")
    assert (art.alterado_por, art.data_ultima_alteracao) == norma_vigente_da_fonte(
        recorte_cc, "art1768_cpt"
    )
    nota = _vigente(recorte_cc, "art1768_cpt").get("publisherNote")
    assert nota and nota in art.anotacoes
    assert not _erros_de(resultado, "art1768")
    assert "CC:art1768" in resultado.relatorio.conflitos_artigo_caput


def test_rn106_status_do_caput_prevalece_tambem_entre_revogado_e_vetado() -> None:
    artigo = _artigo(
        "art1",
        [_caput("art1_cpt", [_versao("Repeal_Version", "(Revogado)", norma="Norma sintética")])],
        versoes_artigo=[_versao("Vetoed_Insertion_Version", "", nome="Art. 1º")],
    )
    r = converter_arvore(_arvore_sintetica(artigo), CC)
    (d,) = r.dispositivos
    assert d.status is StatusDispositivo.REVOGADO
    assert d.revogado_por == "Norma sintética"
    assert r.relatorio.conflitos_artigo_caput == ["CC:art1"]


def test_rn106_decisao_judicial_ignorada(
    recorte_cc: dict[str, Any], resultado: ResultadoConversao, por_id: dict[str, Dispositivo]
) -> None:
    art = por_id["CC:art186"]
    assert art.texto == texto_vigente_da_fonte(recorte_cc, "art186_cpt")
    assert art.status is StatusDispositivo.VIGENTE
    assert art.alterado_por is None
    assert art.anotacoes == ()  # a nota da decisão judicial não é guardada
    assert resultado.relatorio.versoes_judiciais_ignoradas >= 1


def test_rn106_no_so_com_decisao_judicial_vira_erro_no_relatorio() -> None:
    arvore = _arvore_sintetica(
        _artigo(
            "art1", [_caput("art1_cpt", [_versao("Court_Decision_Version", "texto sintético")])]
        )
    )
    r = converter_arvore(arvore, CC)
    assert r.dispositivos == []
    assert _erros_de(r, "art1_cpt")


# --- RN-107: última alteração ----------------------------------------------------------------


def test_rn107_redacao_dada_preenche_alterado_por_e_data(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    art = por_id["CC:art3"]
    assert (art.alterado_por, art.data_ultima_alteracao) == norma_vigente_da_fonte(
        recorte_cc, "art3_cpt"
    )


def test_rn107_incluido_preenche_alterado_por(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    inc = por_id["CC:art44.inc5"]  # na fonte, só a versão de inclusão
    esperado = norma_vigente_da_fonte(recorte_cc, "art44_cpt_inc5,lei-10825-2003-12-22")
    assert (inc.alterado_por, inc.data_ultima_alteracao) == esperado


def test_rn107_artigo_incluido_com_caput_alterado_vale_a_mais_recente(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    art = por_id["CC:art48A"]
    inclusao = norma_vigente_da_fonte(recorte_cc, "art48-1,lei-14195-2021-08-26")
    caput = norma_vigente_da_fonte(recorte_cc, "art48-1_cpt,lei-14195-2021-08-26")
    assert caput[1] > inclusao[1]
    assert (art.alterado_por, art.data_ultima_alteracao) == caput


def test_rn107_norma_so_com_urn_na_fonte(
    recorte_cc: dict[str, Any], resultado: ResultadoConversao
) -> None:
    # A versão vigente do caput do art. 50 traz só a URN da norma, sem nome.
    art = {d.id: d for d in resultado.dispositivos}["CC:art50"]
    esperado = norma_vigente_da_fonte(recorte_cc, "art50_cpt")
    assert esperado[0].startswith("urn:lex:")
    assert (art.alterado_por, art.data_ultima_alteracao) == esperado
    assert "CC:art50" not in resultado.relatorio.sem_data_alteracao


def _norma_da_redacao_restaurada(arvore: dict[str, Any], id_fonte: str) -> tuple[str, date] | None:
    """Lê do recorte a versão anterior mais recente com o mesmo texto da versão restaurada."""
    vs = versoes(no_da_fonte(arvore, id_fonte))
    vigente = _vigente(arvore, id_fonte)
    assert vigente["legislationType"] == "Text_Restoration_Version"
    i = vs.index(vigente)
    # A restauração desfaz as versões de MP imediatamente anteriores.
    while i > 0 and "Medida Provisória" in str(vs[i - 1].get("legislationConsolidates")):
        i -= 1
    origem = vs[i - 1]
    assert origem.get("text") == vigente["text"]
    if origem["legislationType"] == "Original_Version":
        return None
    consolida = origem["legislationConsolidates"]
    m = re.search(r":(\d{4}-\d{2}-\d{2});", consolida["@id"])
    assert m
    return consolida["name"], date.fromisoformat(m.group(1))


def test_rn107_redacao_restaurada_fica_com_a_norma_que_deu_a_redacao(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    id_fonte = "art206-1_cpt,lei-14195-2021-08-26"
    esperado = _norma_da_redacao_restaurada(recorte_cc, id_fonte)
    assert esperado is not None
    # A norma da versão de restauração não é a que deu a redação.
    assert esperado[0] != norma_vigente_da_fonte(recorte_cc, id_fonte)[0]
    art = por_id["CC:art206A"]
    assert (art.alterado_por, art.data_ultima_alteracao) == esperado


def test_rn107_redacao_restaurada_nao_fica_com_a_mp_que_perdeu_eficacia(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    # Na fonte, a versão da MP tem o mesmo texto da versão da lei anterior.
    id_fonte = "art1142_par1,lei-14195-2021-08-26"
    esperado = _norma_da_redacao_restaurada(recorte_cc, id_fonte)
    assert esperado is not None and "Medida Provisória" not in esperado[0]
    par = por_id["CC:art1142.par1"]
    assert (par.alterado_por, par.data_ultima_alteracao) == esperado


def test_rn107_restauracao_sem_mp_imediatamente_antes_vira_erro() -> None:
    vs = [
        _versao(
            "Insertion_Version", "texto sintético", norma="Lei nº 1 de 02/01/2020", vigente=False
        ),
        _versao("Text_Restoration_Version", "texto sintético", norma="Norma sintética"),
    ]
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [_caput("art1_cpt", vs)])), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")


def test_rn107_redacao_restaurada_original_fica_vazia(
    recorte_cc: dict[str, Any], por_id: dict[str, Dispositivo]
) -> None:
    assert _norma_da_redacao_restaurada(recorte_cc, "art423_cpt") is None
    art = por_id["CC:art423"]
    assert (art.alterado_por, art.data_ultima_alteracao) == (None, None)


def test_rn107_restauracao_sem_redacao_anterior_igual_vira_erro() -> None:
    vs = [
        _versao("Original_Version", "texto sintético A", vigente=False),
        _versao(
            "Text_Change_Version",
            "texto sintético B",
            norma="Medida Provisória nº 1 de 02/01/2020",
            vigente=False,
        ),
        _versao("Text_Restoration_Version", "texto sintético C", norma="Norma sintética"),
    ]
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [_caput("art1_cpt", vs)])), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1_cpt")


def test_rn107_data_ausente_e_contada_no_relatorio() -> None:
    versao = _versao("Text_Change_Version", "texto sintético", norma="Norma sem data")
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [_caput("art1_cpt", [versao])])), CC)
    assert r.dispositivos[0].alterado_por == "Norma sem data"
    assert r.dispositivos[0].data_ultima_alteracao is None
    assert r.relatorio.sem_data_alteracao == ["CC:art1"]


def test_rn107_mais_recente_indecidivel_vira_erro() -> None:
    artigo = _artigo(
        "art1",
        [],
        versoes_artigo=[_versao("Insertion_Version", "", norma="Norma sem data", nome="Art. 1º")],
    )
    caput = _caput(
        "art1_cpt",
        [_versao("Insertion_Version", "texto sintético", norma="Lei nº 1 de 02/01/2020")],
    )
    artigo["hasPart"] = [caput]
    r = converter_arvore(_arvore_sintetica(artigo), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1")


def test_rn107_mais_de_uma_alteracao_e_alguma_sem_norma_vira_erro() -> None:
    artigo = _artigo(
        "art1",
        [_caput("art1_cpt", [_versao("Text_Change_Version", "texto sintético")])],
        versoes_artigo=[
            _versao("Insertion_Version", "", nome="Art. 1º", norma="Lei nº 1 de 02/01/2020")
        ],
    )
    r = converter_arvore(_arvore_sintetica(artigo), CC)
    assert r.dispositivos == [] and _erros_de(r, "art1")


def test_rn106_conflito_usa_so_norma_e_anotacoes_do_caput() -> None:
    nota_artigo = _versao("Repeal_Version", "", nome="Art. 1º", norma="Lei nº 2 de 02/01/2021")
    nota_artigo["publisherNote"] = "nota sintética do artigo"
    caput_vigente = _versao(
        "Reinsertion_Version", "texto sintético", norma="Lei nº 3 de 02/01/2022"
    )
    caput_vigente["publisherNote"] = "nota sintética do caput"
    artigo = _artigo(
        "art1",
        [_caput("art1_cpt", [caput_vigente])],
        versoes_artigo=[
            _versao(
                "Insertion_Version",
                "",
                nome="Art. 1º",
                norma="Lei nº 1 de 02/01/2020",
                vigente=False,
            ),
            nota_artigo,
        ],
    )
    r = converter_arvore(_arvore_sintetica(artigo), CC)
    (d,) = r.dispositivos
    assert d.status is StatusDispositivo.VIGENTE
    assert (d.alterado_por, d.data_ultima_alteracao) == ("Lei nº 3 de 02/01/2022", date(2022, 1, 2))
    assert d.anotacoes == ("nota sintética do caput",)
    assert r.relatorio.conflitos_artigo_caput == ["CC:art1"]


# --- Anotações da fonte ---------------------------------------------------------------------


def test_rn106_anotacao_da_fonte_fica_fora_do_texto() -> None:
    versao = _versao("Reinsertion_Version", "texto sintético", norma="Norma sintética")
    versao["publisherNote"] = "nota sintética"
    r = converter_arvore(_arvore_sintetica(_artigo("art1", [_caput("art1_cpt", [versao])])), CC)
    (d,) = r.dispositivos
    assert d.anotacoes == ("nota sintética",)
    assert "nota" not in d.texto


# --- Nós de MP caducada ou convertida (decisão de 30/11/2026) --------------------------------


def test_mp_caducada_ou_convertida_excluida_e_contada(
    resultado: ResultadoConversao, por_id: dict[str, Dispositivo]
) -> None:
    excluidos = resultado.relatorio.excluidos_mp
    assert "art50_par1,mpv-881-2019-04-30" in excluidos
    assert "art206-1,mpv-1040-2021-03-29" in excluidos
    assert all(",mpv-" in e for e in excluidos)
    assert por_id["CC:art50.par1"].id_fonte == "art50_par1,lei-13874-2019-09-20"
    assert not any(",mpv-" in d.id_fonte for d in por_id.values())


def test_exclusao_de_mp_so_atinge_nos_suprimidos(
    recorte_cc: dict[str, Any], resultado: ResultadoConversao
) -> None:
    """Todo nó excluído (e todo descendente) tem, na fonte, versão vigente de supressão com o
    texto marcado como suprimido, ou é nó de artigo sem texto próprio."""
    for id_excluido in resultado.relatorio.excluidos_mp:
        vigente = _vigente(recorte_cc, id_excluido)
        assert vigente["legislationType"] == "Suppression_Version", id_excluido
        texto = str(vigente.get("text") or "")
        assert texto.startswith("(Suprimid") or (
            texto == "" and "_" not in id_excluido.split(",")[0]
        )


def test_mp_com_supressao_de_aplicabilidade_nao_e_excluida() -> None:
    no_mp = _artigo(
        "art2,mpv-1-2020-01-01",
        [
            _caput(
                "art2_cpt,mpv-1-2020-01-01",
                [_versao("Insertion_Version", "texto sintético", norma="Norma sintética")],
            )
        ],
        nome="Art. 2º",
        versoes_artigo=[
            _versao(
                "Applicability_Suppression_Version", "", nome="Art. 2º", norma="Norma sintética"
            )
        ],
    )
    r = converter_arvore(_arvore_sintetica(no_mp), CC)
    assert [d.id for d in r.dispositivos] == ["CC:art2"]
    assert r.relatorio.excluidos_mp == []


def test_mp_sem_supressao_nao_e_excluida() -> None:
    no_mp = _artigo(
        "art2,mpv-1-2020-01-01",
        [_caput("art2_cpt,mpv-1-2020-01-01", [_versao("Insertion_Version", "texto sintético")])],
        nome="Art. 2º",
    )
    r = converter_arvore(_arvore_sintetica(no_mp), CC)
    assert [d.id for d in r.dispositivos] == ["CC:art2"]
    assert r.relatorio.excluidos_mp == []


def test_mp_suprimida_com_descendente_nao_suprimido_vira_erro() -> None:
    filho = {
        "legislationIdentifier": "x!art2_par1,lei-2-2020-01-01",
        "legislationType": _tipo("paragrafo"),
        "workExample": [
            _versao("Insertion_Version", "texto sintético", nome="§ 1º", norma="Norma sintética")
        ],
    }
    no_mp = _artigo(
        "art2,mpv-1-2020-01-01",
        [
            _caput("art2_cpt,mpv-1-2020-01-01", [_versao("Suppression_Version", "(Suprimido)")]),
            filho,
        ],
        nome="Art. 2º",
        versoes_artigo=[
            _versao("Insertion_Version", "", nome="Art. 2º", vigente=False),
            _versao("Suppression_Version", "", nome="Art. 2º"),
        ],
    )
    r = converter_arvore(_arvore_sintetica(no_mp), CC)
    assert r.relatorio.excluidos_mp == []
    assert _erros_de(r, "art2,mpv-1-2020-01-01")


# --- Relatório ------------------------------------------------------------------------------


def test_relatorio_conta_por_nivel_e_status(resultado: ResultadoConversao) -> None:
    rel = resultado.relatorio
    assert rel.total_dispositivos == len(resultado.dispositivos)
    assert sum(rel.por_nivel.values()) == rel.total_dispositivos
    assert sum(rel.por_status.values()) == rel.total_dispositivos


# --- Árvores sintéticas (sem texto legal) ----------------------------------------------------


def _versao(
    tipo: str,
    texto: str,
    *,
    norma: str | None = None,
    nome: str | None = None,
    vigente: bool = True,
) -> dict[str, Any]:
    v: dict[str, Any] = {"legislationType": tipo, "text": texto}
    if norma:
        v["legislationConsolidates"] = {"name": norma}
    if nome:
        v["name"] = nome
    if not vigente:
        v["legislationLegalForce"] = "NotInForce"
    return v


def _tipo(t: str) -> dict[str, str]:
    return {"@id": f"https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.dispositivo:{t}"}


def _caput(
    id_fonte: str, vs: list[dict[str, Any]], filhos: list[dict[str, Any]] | None = None
) -> dict[str, Any]:
    no: dict[str, Any] = {
        "legislationIdentifier": f"x!{id_fonte}",
        "legislationType": _tipo("caput"),
        "workExample": vs,
    }
    if filhos:
        no["hasPart"] = filhos
    return no


def _artigo(
    id_fonte: str,
    filhos: list[dict[str, Any]],
    nome: str = "Art. 1º",
    versoes_artigo: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    return {
        "legislationIdentifier": f"x!{id_fonte}",
        "legislationType": _tipo("artigo"),
        "workExample": versoes_artigo or [_versao("Original_Version", "", nome=nome)],
        "hasPart": filhos,
    }


def _arvore_sintetica(*artigos: dict[str, Any]) -> dict[str, Any]:
    return {
        "legislationIdentifier": "urn:lex:br:federal:lei:2002-01-10;10406",
        "legislationDate": "2002-01-10",
        "legislationType": {"@id": "https://normas.leg.br/x?urn=urn:lex:br:federal:tipo.norma:lei"},
        "headline": "sintético",
        "hasPart": {
            "legislationIdentifier": "x!articulacao",
            "legislationType": _tipo("articulacao"),
            "hasPart": list(artigos),
        },
    }
