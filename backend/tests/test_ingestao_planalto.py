"""Adaptador do HTML compilado do Planalto (etapa 2b).

Os casos de comportamento usam HTML sintético, com texto genérico ("Texto A"), nunca texto de
lei (RN-806). A reconstrução dos 8 diplomas usa os arquivos versionados em `dados/fontes/`.
"""

import json
import re
import shutil
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest

from ipsis.base.arquivos import ler_blocos, ler_diplomas, ler_dispositivos
from ipsis.base.lexml import DatasGuardadas
from ipsis.domain import NivelDispositivo, StatusDispositivo, TipoDiploma
from ipsis.ingestion.catalogo import CATALOGO, Adaptador, EntradaCatalogo
from ipsis.ingestion.coleta import FonteLocalInvalida, ler_fonte_local
from ipsis.ingestion.common import MetadadosDivergentes, MetadadosFonte
from ipsis.ingestion.planalto_html import (
    converter_planalto,
    decodificar,
    ler_rotulo,
    linhas_da_pagina,
    metadados_normas,
)

from .conftest import DIR_BASE, RAIZ

DIR_FONTES = RAIZ / "dados" / "fontes" / "planalto"
DATAS_LEXML = RAIZ / "dados" / "fontes" / "lexml" / "datas_normas.json"
PLANALTO = sorted(i for i, e in CATALOGO.items() if e.adaptador is Adaptador.HTML_PLANALTO)

ENTRADA = EntradaCatalogo(
    id="TESTE",
    nome="Lei de teste",
    tipo=TipoDiploma.LEI,
    numero=1234,
    data=date(2000, 1, 2),
    revogado=False,
    urn_consulta="urn:lex:br:federal:lei:2000-01-02;1234",
    adaptador=Adaptador.HTML_PLANALTO,
    url_planalto="https://www.planalto.gov.br/ccivil_03/leis/l1234.htm",
)
META = MetadadosFonte(
    urn=ENTRADA.urn_consulta,
    tipo=TipoDiploma.LEI,
    numero=1234,
    data=date(2000, 1, 2),
    revogado=False,
    nome="",
)


def _pagina(*corpo: str, entrada: EntradaCatalogo = ENTRADA) -> bytes:
    """Página no formato do Planalto: epígrafe, articulado e assinatura."""
    paragrafos = "".join(f"<p>{c}</p>\n" for c in corpo)
    html = (
        "<html><head><title>x</title></head><body>"
        "<p>LEI Nº 1.234, DE 2 DE JANEIRO DE 2000.</p>\n"
        f"<p>Preâmbulo.</p>\n{paragrafos}"
        "<p>Brasília, 2 de janeiro de 2000; 179º da Independência.</p></body></html>"
    )
    return html.encode("cp1252")


def _converter(*corpo: str, entrada: EntradaCatalogo = ENTRADA):  # type: ignore[no-untyped-def]
    return converter_planalto(_pagina(*corpo, entrada=entrada), entrada, META)


def _por_id(resultado) -> dict:  # type: ignore[no-untyped-def]
    return {d.id: d for d in resultado.dispositivos}


# --- Leitura da página ----------------------------------------------------------------------


def test_planalto_decodifica_cp1252_estrito() -> None:
    assert decodificar("ção".encode("cp1252")) == "ção"
    with pytest.raises(UnicodeDecodeError):
        decodificar(b"\x81")  # byte sem caractere no cp1252


def test_planalto_le_depois_de_html_fechado() -> None:
    """Há páginas com `</html>` no meio; o que vem depois é articulado e não pode sumir."""
    html = "<html><body><p>Art. 1º Texto A.</p></body></html>\n<p>Art. 2º Texto B.</p>"
    assert [ln.completo for ln in linhas_da_pagina(html)] == [
        "Art. 1º Texto A.",
        "Art. 2º Texto B.",
    ]


def test_planalto_risco_por_tag_e_por_estilo() -> None:
    html = (
        "<p><strike>Art. 1º Antigo.</strike></p>"
        '<p><span style="text-decoration: line-through">Art. 1º Velho.</span></p>'
        "<p>Art. 1º Novo.</p>"
    )
    linhas = linhas_da_pagina(html)
    assert [ln.vivo for ln in linhas] == ["", "", "Art. 1º Novo."]
    assert linhas[0].riscado == "Art. 1º Antigo."


@pytest.mark.parametrize(
    ("texto", "segmento"),
    [
        ("Art. 1º Texto.", "art1"),
        ("Art. 1.000. Texto.", "art1000"),
        ("Art. 5º-A. Texto.", "art5A"),
        ("Art. 557 - O relator.", "art557"),  # "O" é a primeira palavra, não sufixo
        ("Art. . 189 - Texto.", "art189"),
        ("Art. 6 o Texto.", "art6"),  # ordinal em <sup> separado pela formatação
        ("§ 1º-A. Texto.", "par1A"),
        ("§ 1 o -A Texto.", "par1A"),
        ("§ 1º - Na mesma.", "par1"),  # "Na" não é sufixo
        ("Parágrafo Único. Texto.", "parunico"),
        ("IV - texto;", "inc4"),
        ("X. texto;", "inc10"),
        ("b) texto;", "alib"),
    ],
)
def test_rn303_planalto_rotulos(texto: str, segmento: str) -> None:
    rot = ler_rotulo(texto)
    assert rot is not None and rot.segmento == segmento


# --- Conversão ------------------------------------------------------------------------------


def test_rn106_planalto_texto_riscado_ignorado_vale_a_ultima_ocorrencia() -> None:
    r = _converter(
        "Art. 1º Texto A:",
        "<strike>I - versão antiga;</strike>",
        "I - versão nova; (Redação dada pela Lei nº 9.999, de 3.4.2010)",
        "Art. 2º Texto B.",
    )
    d = _por_id(r)
    assert d["TESTE:art1.inc1"].texto == "versão nova;"
    assert not r.relatorio.erros


def test_rn107_planalto_redacao_dada_mais_recente() -> None:
    r = _converter(
        "Art. 1º Texto A. (Incluído pela Lei nº 1.111, de 5.6.2001) "
        "(Redação dada pela Lei nº 2.222, de 7.8.2015)",
        "Art. 2º Texto B. (Incluído pela Lei nº 3.333, de 2020)",
    )
    d = _por_id(r)
    assert d["TESTE:art1"].alterado_por == "Lei nº 2.222, de 7.8.2015"
    assert d["TESTE:art1"].data_ultima_alteracao == date(2015, 8, 7)
    assert d["TESTE:art1"].texto == "Texto A."
    # Só o ano: a data fica vazia e o caso é contado (RN-107).
    assert d["TESTE:art2"].data_ultima_alteracao is None
    assert r.relatorio.sem_data_alteracao == ["TESTE:art2"]


def _converter_com_datas(datas, *corpo: str):  # type: ignore[no-untyped-def]
    return converter_planalto(_pagina(*corpo), ENTRADA, META, datas_lexml=datas)


@pytest.mark.parametrize(
    ("norma", "esperada"),
    [
        ("Lei nº 1.111, de 1º.10.1973", date(1973, 10, 1)),  # ordinal no primeiro dia
        ("Decreto-lei nº 1.111, 11.10.1945", date(1945, 10, 11)),  # sem o "de"
    ],
)
def test_rn107_planalto_data_completa_na_fonte(norma: str, esperada: date) -> None:
    """A fonte traz a data completa: ela vale, sem consulta ao LexML."""
    r = _converter_com_datas(lambda *_: None, f"Art. 1º Texto A. (Redação dada pela {norma})")
    assert _por_id(r)["TESTE:art1"].data_ultima_alteracao == esperada
    assert not r.relatorio.sem_data_alteracao and not r.relatorio.datas_pelo_lexml


def test_rn107_planalto_data_so_com_ano_vem_do_lexml() -> None:
    """RN-107: sem data completa na fonte, a data vem dos metadados do LexML."""
    pedidas: list[tuple[str, str, int]] = []

    def datas(tipo: str, numero: str, ano: int) -> date | None:
        pedidas.append((tipo, numero, ano))
        return date(2020, 3, 4)

    r = _converter_com_datas(
        datas,
        "Art. 1º Texto A. (Redação dada pela Lei nº 3.333, de 2020)",
        "Art. 2º Texto B. (Incluído pela Lei Complementar nº 44, de 2020)",
        "Art. 3º Texto C. (Incluído pelo Decreto-lei nº 5.555, de 2020)",
        "Art. 4º Texto D. (Incluído pela Medida Provisória nº 2.180-35, de 2020)",
        "Art. 5º Texto E. (Redação dada pela Lei nº 6.666, de 7.8.2015)",
    )
    d = _por_id(r)
    assert {d[f"TESTE:art{i}"].data_ultima_alteracao for i in range(1, 5)} == {date(2020, 3, 4)}
    assert d["TESTE:art1"].alterado_por == "Lei nº 3.333, de 2020"  # como na fonte
    assert pedidas == [  # a data completa da fonte não é consultada
        ("lei", "3333", 2020),
        ("lei.complementar", "44", 2020),
        ("decreto.lei", "5555", 2020),
        ("medida.provisoria", "2180-35", 2020),
    ]
    assert not r.relatorio.sem_data_alteracao
    assert r.relatorio.datas_pelo_lexml["Lei nº 3.333, de 2020"] == "2020-03-04"


@pytest.mark.parametrize(
    ("resposta", "anotacao"),
    [
        (None, "(Redação dada pela Lei nº 3.333, de 2020)"),  # LexML sem resposta conclusiva
        (date(2019, 3, 4), "(Redação dada pela Lei nº 3.333, de 2020)"),  # ano diferente
        (date(2020, 3, 4), "(Redação dada pelo Ato Complementar nº 7, de 2020)"),  # tipo sem URN
        (date(2020, 3, 4), "(Redação dada pelo Decreto nº 7, de 2020)"),  # decreto: fora
        (date(2020, 3, 4), "(Redação dada pela Lei nº 3.333, de 15 de 2020)"),  # malformada
        (date(2020, 3, 4), "(Redação dada pela Lei nº 3.333, de 20200)"),
        (date(2020, 3, 4), "(Redação dada pela Lei nº 3.333 e pela Lei nº 4.444, de 2020)"),
    ],
)
def test_rn107_planalto_lexml_inconclusivo_deixa_a_data_vazia(
    resposta: date | None, anotacao: str
) -> None:
    r = _converter_com_datas(lambda *_: resposta, f"Art. 1º Texto A. {anotacao}")
    assert _por_id(r)["TESTE:art1"].data_ultima_alteracao is None
    assert r.relatorio.sem_data_alteracao == ["TESTE:art1"]
    assert not r.relatorio.datas_pelo_lexml


@pytest.mark.parametrize(
    ("anotacao", "chave"),
    [
        ("(Incluído pela Leinº 3.333, de 2020)", ("lei", "3333", 2020)),
        ("(Incluído pela Lei 3.333. de 2020)", ("lei", "3333", 2020)),
        ("(Incluído pela Lcp nº 44, de 2020)", ("lei.complementar", "44", 2020)),
        ("(Incluído pelo Decreto Lei nº 5.555, de 2020)", ("decreto.lei", "5555", 2020)),
    ],
)
def test_rn107_planalto_grafias_da_norma_consultadas_no_lexml(
    anotacao: str, chave: tuple[str, str, int]
) -> None:
    """Grafias irregulares da fonte; o título do LexML confere tipo, número e ano."""
    pedidas: list[tuple[str, str, int]] = []

    def datas(*c: object) -> date:
        pedidas.append(c)  # type: ignore[arg-type]
        return date(2020, 3, 4)

    r = _converter_com_datas(datas, f"Art. 1º Texto A. {anotacao}")
    assert pedidas == [chave]
    assert _por_id(r)["TESTE:art1"].data_ultima_alteracao == date(2020, 3, 4)


CLT_TESTE = replace(ENTRADA, id="CLT")
_RESTAB = "(Redação restabelecida pelo Decreto-lei nº 8.987-A, de 1946)"


def test_rn107_planalto_restabelecida_pelo_dl_8987a_e_redacao_original() -> None:
    """Fora da lista do DL 8.080/1945, a redação restaurada é a original: campos vazios, sem
    lacuna no relatório, só a contagem informativa."""
    r = _converter(f"Art. 1º Texto A. {_RESTAB}", entrada=CLT_TESTE)
    d = _por_id(r)["CLT:art1"]
    assert d.alterado_por is None and d.data_ultima_alteracao is None
    assert r.relatorio.redacao_original_restaurada == 1
    assert not r.relatorio.sem_data_alteracao and not r.relatorio.erros


def test_rn107_planalto_restabelecida_na_lista_do_dl_8080_vale_o_dl_8080() -> None:
    """Art. 532 (e §§) está na lista do DL 8.080, de 11/10/1945."""
    r = _converter(
        "Art. 1º Texto A.",
        f"Art. 532. Texto B. {_RESTAB}",
        f"§ 1º Texto C. {_RESTAB}",
        entrada=CLT_TESTE,
    )
    for id_ in ("CLT:art532", "CLT:art532.par1"):
        d = _por_id(r)[id_]
        assert d.alterado_por == "Decreto-lei nº 8.080, de 11.10.1945", id_
        assert d.data_ultima_alteracao == date(1945, 10, 11), id_
    assert r.relatorio.redacao_original_restaurada == 0 and not r.relatorio.erros


def test_rn107_planalto_restabelecida_com_alteracao_posterior_vale_a_mais_recente() -> None:
    r = _converter(
        f"Art. 1º Texto A. {_RESTAB} (Redação dada pela Lei nº 2.222, de 7.8.2015)",
        entrada=CLT_TESTE,
    )
    d = _por_id(r)["CLT:art1"]
    assert d.alterado_por == "Lei nº 2.222, de 7.8.2015"
    assert d.data_ultima_alteracao == date(2015, 8, 7)
    assert r.relatorio.redacao_original_restaurada == 0


def test_rn107_planalto_restabelecida_sem_regra_vira_erro() -> None:
    r = _converter("Art. 1º Texto A. (Redação restabelecida pelo Decreto-lei nº 4, de 1946)")
    assert any("restabelecida" in e for e in r.relatorio.erros)


def test_rn107_clt_os_20_restabelecidos_pelo_dl_8987a_tem_a_redacao_original() -> None:
    """Os 20 dispositivos da CLT com a anotação: nenhum está na lista do DL 8.080, então todos
    ficam com a redação original (campos vazios)."""
    restabelecidos = [
        d
        for d in ler_dispositivos(DIR_BASE, "CLT")
        if any("restabelecida" in a and "8.987-A" in a for a in d.anotacoes)
    ]
    assert [d.id.split(":")[1] for d in restabelecidos] == [
        "art511", "art511.par1", "art511.par2", "art511.par3", "art511.par4",
        "art513", "art513.alia", "art513.alib", "art513.alic", "art513.alid", "art513.alie",
        "art513.parunico",
        "art514", "art514.alia", "art514.alib", "art514.alic", "art514.parunico",
        "art514.parunico.alia", "art514.parunico.alib",
        "art515.parunico",
    ]  # fmt: skip
    for d in restabelecidos:
        assert d.status is StatusDispositivo.VIGENTE, d.id
        assert d.alterado_por is None and d.data_ultima_alteracao is None, d.id
    relatorio = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text())["CLT"]
    assert relatorio["redacao_original_restaurada"] == 20
    assert not set(relatorio["sem_data_alteracao"]) & {d.id for d in restabelecidos}


def test_rn106_planalto_revogado_e_vetado() -> None:
    r = _converter(
        "Art. 1º Texto A:",
        "I - (revogado); (Redação dada pela Lei nº 5.555, de 2.3.2017)",
        "II - (VETADO).",
        "Art. 2º Revogado o prazo, vale o seguinte.",  # texto de lei, não marca
        "<strike>Art. 3º Texto antigo.</strike> (Revogado pela Lei nº 6.666, de 1.2.2003)",
    )
    d = _por_id(r)
    assert d["TESTE:art1.inc1"].status is StatusDispositivo.REVOGADO
    assert d["TESTE:art1.inc1"].revogado_por == "Lei nº 5.555, de 2.3.2017"
    assert d["TESTE:art1.inc2"].status is StatusDispositivo.VETADO
    assert d["TESTE:art2"].status is StatusDispositivo.VIGENTE
    assert d["TESTE:art3"].status is StatusDispositivo.REVOGADO
    assert d["TESTE:art3"].revogado_por == "Lei nº 6.666, de 1.2.2003"


def test_rn106_planalto_rotulo_coletivo_revogado() -> None:
    r = _converter(
        "Art. 1º Texto A.",
        "§§ 1º e 2º (Revogados pela Lei nº 7.777, de 1.1.2001)",
        "Art. 2º a Art. 4º (Revogado pela Lei nº 7.777, de 1.1.2001)",
        "Art. 5º Texto B.",
    )
    d = _por_id(r)
    revogados = ["TESTE:art1.par1", "TESTE:art1.par2", "TESTE:art2", "TESTE:art3", "TESTE:art4"]
    assert all(d[i].status is StatusDispositivo.REVOGADO for i in revogados)
    assert not r.relatorio.erros and not r.relatorio.artigos_ausentes


def test_planalto_pena_completa_o_dispositivo_e_epigrafe_fica_fora() -> None:
    r = _converter(
        "Epígrafe do artigo",
        "Art. 1º Texto A.",
        "Pena - sanção X. (Redação dada pela Lei nº 1.111, de 5.6.2001)",
        "Pena de tentativa",  # epígrafe, não pena
        "Art. 2º Texto B.",
    )
    d = _por_id(r)
    assert d["TESTE:art1"].texto == "Texto A. Pena - sanção X."
    assert d["TESTE:art1"].alterado_por == "Lei nº 1.111, de 5.6.2001"
    assert d["TESTE:art2"].texto == "Texto B."


def test_rn105_planalto_bloco_de_alteracao_fica_fora() -> None:
    r = _converter(
        "Art. 1º A Lei nº 1, de 1990, passa a vigorar com a seguinte redação:",
        "“Art. 9º Texto de outra norma.",
        "Parágrafo único. Mais texto de outra norma.” (NR)",
        "Art. 2º Texto B.",
    )
    assert set(_por_id(r)) == {"TESTE:art1", "TESTE:art2"}
    (bloco,) = r.blocos
    assert bloco.dispositivo_id == "TESTE:art1"
    assert "Texto de outra norma" in bloco.texto and "(NR)" not in bloco.texto


def test_rn105_planalto_bloco_sem_aspas_so_com_norma_nomeada() -> None:
    r = _converter(
        "Art. 1º O Decreto-Lei nº 1, de 1940, passa a vigorar com as seguintes alterações:",
        "1) Art. 9º ......",
        "§ 4º Texto de outra norma.",
        "Art. 2º Será formulado quesito com a seguinte redação:",
        "Pergunta genérica?",
        "§ 1º Texto C.",
        "Art. 3º Texto B.",
    )
    d = _por_id(r)
    assert "TESTE:art1.par4" not in d and len(r.blocos) == 1
    # Sem norma nomeada, a linha não abre bloco: o § 1º do art. 2º continua na base.
    assert "TESTE:art2.par1" in d


def test_planalto_artigo_fora_de_ordem_e_rotulo_ilegivel_viram_erro() -> None:
    r = _converter("Art. 1º Texto A.", "Art. 3º Texto C.", "Art. 2º Texto B.")
    assert any("fora de ordem" in e for e in r.relatorio.erros)
    r = _converter("Art. 1º Texto A.", "Artigo segundo, texto B.")
    assert any("rótulo não reconhecido" in e for e in r.relatorio.erros)


def test_planalto_artigo_ausente_e_vigente_sem_texto_vao_ao_relatorio() -> None:
    r = _converter("Art. 1º Texto A.", "§ 1º (Vide ADIN nº 1)", "Art. 3º Texto C.")
    assert r.relatorio.artigos_ausentes == [2]
    assert r.relatorio.vigentes_sem_texto == ["TESTE:art1.par1"]


def test_rn102_planalto_ultima_redacao_do_revogado() -> None:
    """No diploma revogado tudo está riscado: o risco é ignorado e vale a última ocorrência."""
    entrada = replace(ENTRADA, revogado=True)
    r = _converter(
        "<strike>Art. 1º Texto A:</strike>",
        "<strike>I - versão antiga;</strike>",
        "<strike>II - versão antiga;</strike>",
        "<strike>I - versão nova;</strike>",
        "<strike>Art. 2º Texto B.</strike>",
        entrada=entrada,
    )
    d = _por_id(r)
    assert d["TESTE:art1.inc1"].texto == "versão nova;"
    assert "TESTE:art1.inc2" not in d  # a lista recomeçou: a versão anterior sai inteira
    assert not r.relatorio.erros


def test_rn103_planalto_epigrafe_confere_catalogo() -> None:
    errada = replace(ENTRADA, numero=4321)
    with pytest.raises(MetadadosDivergentes):
        converter_planalto(_pagina("Art. 1º Texto A."), errada, META)


def test_rn103_planalto_tipo_dos_metadados_vem_da_urn() -> None:
    meta = metadados_normas(
        {
            "legislationIdentifier": "urn:lex:br:federal:lei:1973-01-11;5869",
            "legislationType": "Lei Ordinária",
            "legislationDate": "1973-01-11",
            "legislationLegalForce": "NotInForce",
        }
    )
    assert meta.tipo is TipoDiploma.LEI and meta.numero == 5869 and meta.revogado


# --- Fonte local (RN-104, RN-109) -------------------------------------------------------------


def test_rn104_planalto_sha_diferente_recusa(tmp_path: Path) -> None:
    e = CATALOGO["CDC"]
    copia = tmp_path / "planalto"
    shutil.copytree(DIR_FONTES, copia)
    assert ler_fonte_local(copia, "CDC", e.url).texto.data_coleta == date(2026, 12, 3)
    arquivo = (
        copia / json.loads((copia / "manifesto.json").read_text())["diplomas"]["CDC"]["arquivo"]
    )
    arquivo.write_bytes(arquivo.read_bytes() + b" ")
    with pytest.raises(FonteLocalInvalida, match="SHA-256"):
        ler_fonte_local(copia, "CDC", e.url)
    with pytest.raises(FonteLocalInvalida, match="URL"):
        ler_fonte_local(DIR_FONTES, "CDC", "https://www.planalto.gov.br/outra.htm")


@pytest.mark.parametrize("diploma_id", PLANALTO)
def test_rn109_planalto_base_reconstruida_dos_arquivos_e_identica(diploma_id: str) -> None:
    e = CATALOGO[diploma_id]
    fonte = ler_fonte_local(DIR_FONTES, diploma_id, e.url)
    meta = metadados_normas(json.loads(fonte.metadados.conteudo))
    r = converter_planalto(fonte.texto.conteudo, e, meta, DatasGuardadas(DATAS_LEXML, None))
    assert not r.relatorio.erros
    assert r.dispositivos == ler_dispositivos(DIR_BASE, diploma_id)
    assert r.blocos == ler_blocos(DIR_BASE, diploma_id)
    (diploma,) = [d for d in ler_diplomas(DIR_BASE) if d.id == diploma_id]
    assert diploma.hash_fonte == fonte.texto.hash_sha256 and diploma.urn == meta.urn
    assert diploma.revogado == e.revogado


def test_rn102_planalto_diplomas_de_diagnostico_revogados() -> None:
    revogados = {d.id for d in ler_diplomas(DIR_BASE) if d.revogado}
    assert revogados == {"CPC_1973", "CC_1916"}


def test_planalto_clt_e_cc_1916_comecam_no_articulado_certo() -> None:
    """CLT: os arts. 1º e 2º do decreto-lei de aprovação não entram; CC/1916: a Introdução não."""
    for diploma_id in ("CLT", "CC_1916"):
        artigos = [
            d for d in ler_dispositivos(DIR_BASE, diploma_id) if d.nivel is NivelDispositivo.ARTIGO
        ]
        numeros = [int(d.id.split(":art")[1].rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ")) for d in artigos]
        assert numeros.count(1) == 1, diploma_id


# --- Achados da revisão (revisor-rn, 03/12/2026) ----------------------------------------------


def test_rn303_planalto_romano_com_l_minusculo_vira_i_e_vai_ao_relatorio() -> None:
    r = _converter("Art. 1º Texto A:", "I - a;", "Il - b;", "lII - c;", "IV - d;", "V - e;",
                   "Vl - f;", "Vll - g;", "VlIl - h;")  # fmt: skip
    ids = [d.id for d in r.dispositivos]
    assert ids == ["TESTE:art1"] + [f"TESTE:art1.inc{n}" for n in range(1, 9)]
    assert _por_id(r)["TESTE:art1.inc2"].texto == "b;"
    assert len(r.relatorio.rotulos_corrigidos) == 5 and not r.relatorio.erros


def test_rn105_planalto_linha_com_cara_de_rotulo_nao_lida_vira_erro() -> None:
    r = _converter("Art. 1º Texto A:", "I - a;", "II - b;", "III c;")
    assert any("rótulo não reconhecido" in e for e in r.relatorio.erros)


def test_rn106_planalto_rotulo_vivo_repetido_em_diploma_vigente_vira_erro() -> None:
    r = _converter("Art. 1º Texto A.", "Art. 1º Texto B.")
    assert any("repetido" in e for e in r.relatorio.erros)


def test_rn303_planalto_sufixo_sem_hifen() -> None:
    rot = ler_rotulo("Art. 401A. (VETADO)")
    assert rot is not None and rot.segmento == "art401A"


def test_rn303_planalto_sufixo_duplo_fica_fora_e_vai_ao_relatorio() -> None:
    """ "Art. 2-A-B." não tem ID na RN-303: o dispositivo e os filhos ficam fora, listados."""
    r = _converter(
        "Art. 1º Texto A.",
        "Art. 2º Texto B.",
        "Art. 2º-A. Texto C.",
        "Art. 2º-A-B. Texto D:",
        "I - texto E;",
        "Art. 3º Texto F.",
    )
    d = _por_id(r)
    assert list(d) == ["TESTE:art1", "TESTE:art2", "TESTE:art2A", "TESTE:art3"]
    assert d["TESTE:art2A"].texto == "Texto C."
    assert r.relatorio.rotulos_fora_da_rn303 == ["Art. 2º-A-B."]
    assert not r.relatorio.erros and not r.relatorio.rotulos_repetidos


def test_rn105_planalto_pena_depois_de_inciso_vai_ao_dispositivo_da_lista() -> None:
    r = _converter(
        "Art. 1º Texto A.",
        "§ 1º Texto B:",
        "I - texto C;",
        "II - texto D.",
        "Pena - sanção X.",
        "Art. 2º Texto E.",
    )
    d = _por_id(r)
    assert d["TESTE:art1.par1"].texto == "Texto B: Pena - sanção X."
    assert d["TESTE:art1.par1.inc2"].texto == "texto D."


def test_rn105_planalto_linha_sem_rotulo_depois_de_dois_pontos_vira_erro() -> None:
    r = _converter("Art. 1º Texto A:", "Linha sem rótulo.", "Art. 2º Texto B.")
    assert any("sem rótulo" in e for e in r.relatorio.erros)


def test_rn105_planalto_trechos_sem_rotulo_conferidos(monkeypatch: pytest.MonkeyPatch) -> None:
    from ipsis.ingestion.planalto_html import tables  # where the tables live (setitem)

    monkeypatch.setitem(
        tables.SEM_ROTULO,
        "TESTE",
        {
            "TESTE:art1": "continuacao",
            "TESTE:art2": "tabela",
            "TESTE:art3.par1": "tabela",
            "TESTE:art4": "epigrafe",
        },
    )
    r = _converter(
        "Art. 1º Texto A:",
        "Linha B;",
        "Linha C.",
        "Art. 2º Texto D:",
        "Coluna",
        "a) célula",
        "Parágrafo único. Texto E.",
        "Art. 3º Texto F.",
        "§ 1º Texto G:",
        "Coluna",
        "a) célula",
        "§ 2º Texto H.",
        "Art. 4º Texto I:",
        "Epígrafe",
        "I - texto J.",
    )
    d = _por_id(r)
    assert d["TESTE:art1"].texto == "Texto A: Linha B; Linha C."
    assert "TESTE:art2.alia" not in d and d["TESTE:art2.parunico"].texto == "Texto E."
    assert "TESTE:art3.par1.alia" not in d and d["TESTE:art3.par2"].texto == "Texto H."
    assert d["TESTE:art4.inc1"].texto == "texto J."
    assert r.relatorio.tabelas_fora == ["TESTE:art2", "TESTE:art3.par1"]
    assert not r.relatorio.erros


def test_rn105_planalto_paragrafo_de_continuacao_conferido(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Linha sem rótulo depois de um dispositivo que termina em ponto: só a tabela fechada
    `SEM_ROTULO` a junta ao texto; fora dela, continua como epígrafe (fora da base)."""
    from ipsis.ingestion.planalto_html import tables  # where the tables live (setitem)

    monkeypatch.setitem(
        tables.SEM_ROTULO,
        "TESTE",
        {
            "TESTE:art1": "continuacao",
            "TESTE:art2.par1": "continuacao",
            "TESTE:art3": "retificacao",
            "TESTE:art4.inc1": "sem_dono",
            "TESTE:art7": "continuacao",
        },
    )
    r = _converter(
        "Art. 1º Texto A.",
        "Linha B.",
        "Linha C:",
        "I - texto D.",
        "Art. 2º Texto E.",
        "§ 1º Texto F.",
        "Linha G. (Redação dada pela Lei nº 1.111, de 5.6.2001)",
        "CAPÍTULO II",
        "Epígrafe H",
        "Art. 3º Texto I.",
        "Diga-se J em vez de K.",
        "Art. 4º Texto L:",
        "I - texto M;",
        "Linha N.",
        "II - texto O.",
        "Art. 5º Texto P.",
        "Epígrafe Q",
        "Art. 6º Texto R.",
        "Art. 7º Texto S.",
        "Linha T.",
        "Epígrafe U",
        "Art. 8º Texto V.",
    )
    d = _por_id(r)
    assert d["TESTE:art1"].texto == "Texto A. Linha B. Linha C:"
    assert d["TESTE:art1.inc1"].texto == "texto D."
    assert d["TESTE:art2.par1"].texto == "Texto F. Linha G."
    assert d["TESTE:art2.par1"].alterado_por == "Lei nº 1.111, de 5.6.2001"
    assert d["TESTE:art3"].texto == "Texto I."
    assert d["TESTE:art4.inc1"].texto == "texto M;"
    assert d["TESTE:art4"].texto == "Texto L:"
    assert d["TESTE:art5"].texto == "Texto P."
    assert d["TESTE:art7"].texto == "Texto S. Linha T."  # a epígrafe seguinte fica fora
    fora = r.relatorio.linhas_fora_de_dispositivo
    assert fora["nota_de_retificacao"] == 1 and fora["continuacao_sem_dono"] == 1
    assert not r.relatorio.erros


def test_rn105_planalto_paragrafos_de_continuacao_na_base() -> None:
    """CC/1916 e CPC/1973: as linhas de continuação conferidas na página estão no texto (casos
    da tabela `SEM_ROTULO`, sem texto de lei)."""
    relatorio = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text())
    assert relatorio["CC_1916"]["linhas_fora_de_dispositivo"]["nota_de_retificacao"] == 3
    assert relatorio["CC_1916"]["linhas_fora_de_dispositivo"]["continuacao_sem_dono"] == 2
    cc = {d.id: d for d in ler_dispositivos(DIR_BASE, "CC_1916")}
    assert cc["CC_1916:art233"].texto.endswith(":") and "CC_1916:art233.inc1" in cc
    cpc = {d.id: d for d in ler_dispositivos(DIR_BASE, "CPC_1973")}
    # O art. 690, § 1º, também está na tabela, mas a redação antiga (com a linha) é substituída.
    for i in ("CPC_1973:art13", "CPC_1973:art99.parunico"):
        assert cpc[i].texto.endswith(":") and f"{i}.inc1" in cpc, i


def test_rn106_planalto_paragrafo_unico_renumerado_fica_so_no_par1() -> None:
    """A página traz o "Parágrafo único" antigo logo antes do "§ 1º" que o renumerou (sem
    riscar): o dispositivo fica só na posição nova, e o caso vai ao relatório."""
    r = _converter(
        "Art. 1º Texto A.",
        "Parágrafo único. Texto B.",
        "§ 1º Texto B. (Renumerado pela Lei nº 1.111, de 5.6.2001)",
        "§ 2º Texto C. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "Art. 2º Texto D.",
        "Parágrafo único. Texto E.",
        "Art. 3º Texto F.",
        "Parágrafo único. Texto G.",
        "§ 1º (VETADO). (Redação dada pela Lei nº 1.111, de 5.6.2001)",
    )
    d = _por_id(r)
    assert "TESTE:art1.parunico" not in d
    # § 1º vetado: a renumeração caiu com o veto, e o parágrafo único continua.
    assert d["TESTE:art3.parunico"].texto == "Texto G."
    assert d["TESTE:art3.par1"].status is StatusDispositivo.VETADO
    assert d["TESTE:art1.par1"].texto == "Texto B." and "TESTE:art1.par2" in d
    assert d["TESTE:art2.parunico"].texto == "Texto E."
    assert r.relatorio.paragrafos_unicos_renumerados == ["TESTE:art1.parunico"]
    assert not r.relatorio.erros


def test_rn106_planalto_paragrafo_unico_sem_prova_de_renumeracao_fica() -> None:
    """Diploma vigente: sem "Renumerado" e com outro texto no § 1º, nada indica que o parágrafo
    único foi renumerado; e um parágrafo único revogado convive com o § 1º (decisão de
    04/12/2026)."""
    r = _converter(
        "Art. 1º Texto A.",
        "Parágrafo único. Texto B.",
        "§ 1º Texto C. (Redação dada pela Lei nº 1.111, de 5.6.2001)",
        "Art. 2º Texto D.",
        "Parágrafo único. (Revogado pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto E. (Renumerado pela Lei nº 1.111, de 5.6.2001)",
    )
    d = _por_id(r)
    assert "TESTE:art1.parunico" in d and "TESTE:art1.par1" in d
    assert d["TESTE:art2.parunico"].status is StatusDispositivo.REVOGADO
    assert not r.relatorio.paragrafos_unicos_renumerados


def test_rn106_planalto_paragrafo_renumerado_leva_o_historico() -> None:
    """RN-106/107: o § 1º leva o histórico do parágrafo único; a renumeração não é alteração,
    mas "com nova redação" é."""
    r = _converter(
        "Art. 1º Texto A.",
        "Parágrafo único. Texto B. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto B. (Renumerado pela Lei nº 2.222, de 7.8.2015)",
        "Art. 2º Texto C.",
        "Parágrafo único. Texto D. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto E. (Renumerado do parágrafo único com nova redação, pela Lei nº 2.222, de "
        "7.8.2015)",
        "Art. 3º Texto F.",
        "Parágrafo único. Texto G. (Incluído pela Lei nº 1.111, de 5.6.2001)",
        "§ 1º Texto H. (Renumerado pela Lei nº 2.222, de 7.8.2015)",
    )
    d = _por_id(r)
    # Outro texto: a página não diz de onde veio o § 1º, e o histórico não passa.
    assert "TESTE:art3.parunico" not in d and d["TESTE:art3.par1"].alterado_por is None
    assert d["TESTE:art1.par1"].alterado_por == "Lei nº 1.111, de 5.6.2001"
    assert d["TESTE:art2.par1"].alterado_por == "Lei nº 2.222, de 7.8.2015"
    assert r.relatorio.paragrafos_unicos_renumerados == [
        "TESTE:art1.parunico",
        "TESTE:art2.parunico",
        "TESTE:art3.parunico",
    ]


def test_rn107_planalto_ano_errado_na_anotacao_corrigido_pela_tabela(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from ipsis.ingestion.planalto_html import tables  # where the tables live (setitem)

    monkeypatch.setitem(
        tables.CORRECOES_DE_ANOTACAO,
        "TESTE",
        {"Lei nº 2.222, de 20150)": "Lei nº 2.222, de 2015)"},
    )
    r = _converter("Art. 1º Texto A. (Redação dada pela Lei nº 2.222, de 20150)")
    assert _por_id(r)["TESTE:art1"].alterado_por == "Lei nº 2.222, de 2015"
    assert r.relatorio.anotacoes_corrigidas == [
        "'Lei nº 2.222, de 20150)' → 'Lei nº 2.222, de 2015)'"
    ]


def test_rn106_planalto_sem_paragrafo_unico_ao_lado_do_par1_na_base() -> None:
    """Parágrafo único e § 1º do mesmo dono, ambos vigentes, não existem juntos."""
    for diploma_id in PLANALTO:
        ds = {d.id: d for d in ler_dispositivos(DIR_BASE, diploma_id)}
        juntos = [
            i
            for i, d in ds.items()
            if i.endswith(".parunico")
            and (par1 := ds.get(i.removesuffix(".parunico") + ".par1")) is not None
            and d.status is par1.status is StatusDispositivo.VIGENTE
        ]
        assert juntos == [], diploma_id


def test_rn106_planalto_revogado_com_ponto_solto_fica_com_a_marca() -> None:
    r = _converter("Art. 1º Texto A.", "Art. 2º (Revogado pela Lei nº 1.111, de 5.6.2001).")
    d = _por_id(r)["TESTE:art2"]
    assert d.status is StatusDispositivo.REVOGADO and d.texto.strip(".") != ""


def test_rn105_planalto_sem_lacuna_na_sequencia_dos_irmaos() -> None:
    """Incisos, parágrafos e alíneas de cada pai vêm em sequência, sem buraco: um buraco é
    dispositivo perdido pela leitura (ou ausente da fonte, listado no relatório)."""
    relatorio = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text())
    for diploma_id in PLANALTO:
        assert relatorio[diploma_id]["lacunas_de_sequencia"] == LACUNAS_CONHECIDAS.get(
            diploma_id, []
        ), diploma_id


# CLT, art. 682: a página começa a lista no inciso II (o I não aparece nem riscado).
LACUNAS_CONHECIDAS: dict[str, list[str]] = {"CLT": ["CLT:art682.inc1"]}


def test_rn105_planalto_base_sem_os_defeitos_da_revisao() -> None:
    """Casos concretos da revisão de 03/12/2026, conferidos na base (sem texto de lei)."""
    cpp = {d.id: d for d in ler_dispositivos(DIR_BASE, "CPP")}
    # "Il -" lido como inciso II; as alíneas são dele, não do inciso I.
    assert "CPP:art78.inc2.alia" in cpp and "CPP:art78.inc1.alia" not in cpp
    cp = {d.id: d for d in ler_dispositivos(DIR_BASE, "CP")}
    # "Art. 359-M-A." não sobrescreve o 359-M (rótulo sem sufixo quebrado).
    assert cp["CP:art359M"].rotulo.rstrip(".") == "Art. 359-M"
    clt = {d.id: d for d in ler_dispositivos(DIR_BASE, "CLT")}
    assert "CLT:art401A" in clt and "CLT:art401B" in clt
    assert clt["CLT:art401"].status is StatusDispositivo.VIGENTE
    assert clt["CLT:art401"].rotulo.startswith("Art. 401 ")
    for diploma_id in PLANALTO:
        for d in ler_dispositivos(DIR_BASE, diploma_id):
            assert not re.search(r"\d-$|-[A-Z]-$", d.rotulo), d.id
            assert d.texto.strip(" .;,:") or d.status is StatusDispositivo.VIGENTE, d.id
            # Pena em inciso só onde a lista tem pena por inciso (CP, art. 197).
            if d.nivel in (NivelDispositivo.INCISO, NivelDispositivo.ALINEA) and re.search(
                r"(?:^|\. )Pena\s*[-–—]", d.texto
            ):
                assert d.id in {"CP:art197.inc1", "CP:art197.inc2"}, d.id


# --- Segunda revisão (03/12/2026) -------------------------------------------------------------


def test_rn303_planalto_alinea_continua_a_lista_depois_de_incisos() -> None:
    """Caso da CLT, art. 652: "a) …:", incisos, "b) …" — a alínea b volta ao artigo."""
    r = _converter("Art. 1º Texto A:", "a) texto B:", "I - texto C;", "II - texto D;",
                   "b) texto E.", "Art. 2º Texto F.")  # fmt: skip
    d = _por_id(r)
    assert d["TESTE:art1.alib"].texto == "texto E." and not r.relatorio.erros
    # RN-105 v1.6: os incisos da alínea a ficam no artigo e vão para a lista do relatório.
    # RN-105 v1.7: com a posição de cada um na fonte.
    assert r.relatorio.estrutura_fora_do_padrao == {
        "TESTE:art1.inc1": "TESTE:art1.alia.inc1",
        "TESTE:art1.inc2": "TESTE:art1.alia.inc2",
    }


def test_rn105_planalto_estrutura_fora_do_padrao_na_base() -> None:
    """CLT, art. 652: os cinco incisos da alínea a ficam no artigo e são listados."""
    relatorio = json.loads((DIR_BASE / "relatorio_ingestao.json").read_text("utf-8"))
    assert relatorio["CLT"]["estrutura_fora_do_padrao"] == {
        f"CLT:art652.inc{i}": f"CLT:art652.alia.inc{i}" for i in range(1, 6)
    }
    for diploma_id in PLANALTO:
        if diploma_id != "CLT":
            assert relatorio[diploma_id]["estrutura_fora_do_padrao"] == {}, diploma_id


def test_rn303_planalto_alinea_que_saltaria_outro_pai_vira_erro() -> None:
    r = _converter("Art. 1º Texto A:", "a) texto B.", "§ 1º Texto C:", "<s>a) texto D;</s>",
                   "b) texto E.", "Art. 2º Texto F.")  # fmt: skip
    assert "TESTE:art1.alib" not in _por_id(r)
    assert any("alínea" in e for e in r.relatorio.erros)


def test_rn106_planalto_revogado_com_dois_pontos_soltos_fica_com_a_marca() -> None:
    r = _converter("Art. 1º Texto A.", "Art. 2º (Revogado pela Lei nº 1.111, de 5.6.2001):")
    assert _por_id(r)["TESTE:art2"].texto == "(Revogado)"


def test_rn105_planalto_pena_por_inciso_so_quando_o_inciso_termina_em_dois_pontos() -> None:
    positivo = _converter("Art. 1º Texto A:", "I - texto B:", "Pena - sanção X;",
                          "II - texto C:", "Pena - sanção Y.", "Art. 2º Texto D.")  # fmt: skip
    d = _por_id(positivo)
    assert d["TESTE:art1.inc1"].texto == "texto B: Pena - sanção X;"
    assert d["TESTE:art1.inc2"].texto == "texto C: Pena - sanção Y."
    assert d["TESTE:art1"].texto == "Texto A:"
    negativo = _converter("Art. 1º Texto A:", "I - texto B;", "II - texto C.",
                          "Pena - sanção X.", "III - texto D.", "Art. 2º Texto E.")  # fmt: skip
    d = _por_id(negativo)
    assert d["TESTE:art1"].texto == "Texto A: Pena - sanção X."
    assert d["TESTE:art1.inc2"].texto == "texto C."


def test_planalto_anexo_encerra_o_articulado() -> None:
    r = _converter("Art. 1º Texto A.", "ANEXO", "1º GRUPO - Coluna", "Art. 2º Linha de quadro.")
    assert list(_por_id(r)) == ["TESTE:art1"] and not r.relatorio.erros


def test_planalto_medida_administrativa_completa_o_dispositivo() -> None:
    r = _converter("Art. 1º Texto A.", "Medida Administrativa - sanção X.", "Art. 2º Texto B.")
    assert _por_id(r)["TESTE:art1"].texto == "Texto A. Medida Administrativa - sanção X."


def test_rn303_planalto_sufixo_duplo_termina_no_titulo_seguinte() -> None:
    r = _converter("Art. 1º Texto A.", "Art. 1º-A-B. Texto B.", "CAPÍTULO II",
                   "(Incluído pela Lei nº 1.111, de 5.6.2001)", "Art. 2º Texto C.")  # fmt: skip
    d = _por_id(r)
    assert list(d) == ["TESTE:art1", "TESTE:art2"]
    assert d["TESTE:art2"].alterado_por is None and not r.relatorio.erros
