"""RN-401 a RN-407 e RN-501 a RN-506: validador sobre uma base sintética.

A base falsa usa frases inventadas, sem texto de lei (RN-806); os IDs só têm a forma da RN-303.
"""

import logging
from dataclasses import dataclass, field, replace
from datetime import date

import pytest

from ipsis.citations.diplomas import NormaEscrita
from ipsis.citations.normalizacao import CitacaoNormalizada
from ipsis.config import Config
from ipsis.domain import (
    Aviso,
    BlocoAlteracao,
    Citacao,
    Diploma,
    Dispositivo,
    EstadoCitacao,
    MetodoExtracao,
    NivelDispositivo,
    StatusDispositivo,
    TipoCitacao,
    TipoDiploma,
    TipoErro,
)
from ipsis.validator.explicacoes import LIMITE, templates
from ipsis.validator.indice import IndiceBase
from ipsis.validator.validador import Validador

C = EstadoCitacao
T = TipoErro
VIG, REV = StatusDispositivo.VIGENTE, StatusDispositivo.REVOGADO
BASE = date(2026, 12, 1)

# Frases sintéticas (dez palavras ou mais), distintas entre si.
F_ART1 = "o gato azul pula o muro alto e corre pelo quintal da casa velha"
F_ART1_INC1 = "a raposa vermelha dorme sob a figueira grande perto do riacho frio"
F_ART1_INC2 = "o cavalo branco bebe agua no cocho de pedra junto ao celeiro antigo"
F_ART2 = "a coruja parda observa a lua cheia do alto do campanario da igreja"
F_ART2_PAR1 = "o lobo cinzento atravessa a floresta escura em busca de abrigo seguro"
F_ART3 = "o peixe dourado nada em circulos no aquario redondo da sala de estar"
F_ART4 = "a tartaruga lenta caminha pela areia morna da praia deserta ao entardecer"
F_REPETIDA = "a abelha operaria visita as flores amarelas do jardim florido toda manha"
F_BLOCO = "o pato marrom nada no lago tranquilo do parque municipal durante a tarde"
F_INC_NOVE = "o urso pardo pesca salmao no rio gelado da montanha alta"
F_PAR_NOVE = "a foca cinza descansa na pedra lisa do litoral frio do sul"
F_OUTRO = "a girafa alta come folhas verdes da copa da arvore mais alta da savana"


def _disp(
    id_: str,
    pai: str | None,
    ordem: int,
    texto: str,
    nivel: NivelDispositivo,
    status: StatusDispositivo = VIG,
    **kw: object,
) -> Dispositivo:
    return Dispositivo(
        id_,
        id_.split(":")[0],
        pai,
        ordem,
        "r",
        texto,
        status,
        nivel=nivel,
        **kw,  # type: ignore[arg-type]
    )


A, P, INC = NivelDispositivo.ARTIGO, NivelDispositivo.PARAGRAFO, NivelDispositivo.INCISO


def _diploma(id_: str, revogado: bool = False) -> Diploma:
    return Diploma(id_, id_, TipoDiploma.LEI, 1, BASE, "urn", revogado, "f", "u", BASE)


@dataclass
class RepoFalso:
    diplomas: list[Diploma]
    dispositivos: list[Dispositivo]
    blocos: list[BlocoAlteracao] = field(default_factory=list)
    estrutura: dict[str, str] = field(default_factory=dict)

    def listar_diplomas(self) -> list[Diploma]:
        return self.diplomas

    def obter_diploma(self, diploma_id: str) -> Diploma | None:
        return next((d for d in self.diplomas if d.id == diploma_id), None)

    def obter_dispositivo(self, dispositivo_id: str) -> Dispositivo | None:
        return next((d for d in self.dispositivos if d.id == dispositivo_id), None)

    def filhos(self, dispositivo_id: str) -> list[Dispositivo]:
        return [d for d in self.dispositivos if d.pai_id == dispositivo_id]

    def listar_dispositivos(self, diploma_id: str) -> list[Dispositivo]:
        return [d for d in self.dispositivos if d.diploma_id == diploma_id]

    def data_base(self) -> date | None:
        return BASE

    def blocos_alteracao(self) -> list[BlocoAlteracao]:
        return self.blocos

    def estrutura_fora_do_padrao(self) -> dict[str, str]:
        return self.estrutura


def _repo() -> RepoFalso:
    cc = [
        _disp("CC:art1", None, 1, F_ART1, A),
        _disp("CC:art1.inc1", "CC:art1", 2, F_ART1_INC1, INC),
        _disp("CC:art1.inc2", "CC:art1", 3, F_ART1_INC2, INC),
        _disp("CC:art2", None, 4, F_ART2, A, alterado_por="Lei nº 1/2000"),
        _disp("CC:art2.par1", "CC:art2", 5, F_ART2_PAR1, P),
        _disp("CC:art3", None, 6, F_ART3 + " " + F_REPETIDA, A),
        _disp(
            "CC:art4",
            None,
            7,
            "(Revogado)",
            A,
            REV,
            revogado_por="Lei nº 2/2010",
        ),
        _disp("CC:art4.inc1", "CC:art4", 8, F_ART4, INC),
        _disp("CC:art5", None, 9, F_REPETIDA, A),
        _disp("CC:art6", None, 10, F_BLOCO, A),
        _disp(
            "CC:art7",
            None,
            11,
            "texto sem relacao",
            A,
            data_ultima_alteracao=date(2026, 6, 1),
        ),
        _disp("CC:art8", None, 12, "outro texto qualquer", A),
        _disp("CC:art8.parunico", "CC:art8", 13, "paragrafo unico sintetico", P),
        _disp("CC:art8.inc1", "CC:art8", 14, "inciso primeiro sintetico", INC),
        _disp("CC:art9", None, 15, "artigo nove sintetico", A),
        _disp("CC:art9.inc2", "CC:art9", 16, F_INC_NOVE, INC),
        _disp("CC:art9.par2", "CC:art9", 17, F_PAR_NOVE, P),
    ]
    cpc = [
        _disp("CPC:art1", None, 1, F_OUTRO, A),
        _disp("CPC:art2", None, 2, "a lebre veloz corre", A),
    ]
    antigo = [_disp("CC_1916:art9", None, 1, F_ART4 + " antigo", A, REV)]
    blocos = [BlocoAlteracao("CPC", "CPC:art2", "b1", F_BLOCO)]
    return RepoFalso(
        [_diploma("CC"), _diploma("CPC"), _diploma("CC_1916", revogado=True)],
        cc + cpc + antigo,
        blocos,
    )


class ConsultaFalsa:
    def __init__(self, resposta: bool | None) -> None:
        self.resposta = resposta

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        return self.resposta


@pytest.fixture(scope="module")
def indice() -> IndiceBase:
    return IndiceBase(_repo())


def _validador(indice: IndiceBase, consulta: bool | None = True, **cfg: object) -> Validador:
    return Validador(indice, ConsultaFalsa(consulta), Config(**cfg))  # type: ignore[arg-type]


def _cit(
    diploma_id: str | None,
    caminho: str | None,
    texto_citado: str | None = None,
    **kw: object,
) -> CitacaoNormalizada:
    especifica = (
        caminho
        or kw.get("romano_invalido")
        or kw.get("dispositivo_ilegivel")
        or kw.get("sufixo_encadeado")
    )
    tipo = TipoCitacao.ESPECIFICA if especifica else TipoCitacao.GENERICA
    c = Citacao(0, 10, "art. X do Y", tipo, "Y", "art. X", texto_citado, MetodoExtracao.REGRA)
    return CitacaoNormalizada(c, diploma_id=diploma_id, caminho=caminho, **kw)  # type: ignore[arg-type]


def _r(indice: IndiceBase, n: CitacaoNormalizada, **kw: object):  # type: ignore[no-untyped-def]
    return _validador(indice, **kw).validar(n)


def _cinco(frase: str) -> str:
    return " ".join(frase.split()[:5])


# --- Referência genérica e passo 1 ---------------------------------------------------------------


def test_rn207_generica_nao_e_validada(indice: IndiceBase) -> None:
    assert _r(indice, _cit("CC", None)).estado is C.REFERENCIA_GENERICA


@pytest.mark.parametrize(
    ("resposta", "estado", "erros", "avisos"),
    [
        (True, C.FORA_DA_BASE, (), ()),  # 1a
        (False, C.DIVERGENTE, (T.T1,), ()),  # 1b
        (None, C.FORA_DA_BASE, (), (Aviso.VERIFICACAO_INCOMPLETA,)),  # 1c
    ],
)
def test_rn402_1abc_norma_por_numero_consulta_o_lexml(
    indice: IndiceBase,
    resposta: bool | None,
    estado: EstadoCitacao,
    erros: tuple[TipoErro, ...],
    avisos: tuple[Aviso, ...],
) -> None:
    n = _cit(None, "art1", norma=NormaEscrita(TipoDiploma.LEI, 14713, 2023))
    r = _r(indice, n, consulta=resposta)
    assert (r.estado, r.erros, r.avisos) == (estado, erros, avisos)
    assert r.correcao is None


def test_rn402_1d_apelido_fora_do_dicionario(indice: IndiceBase) -> None:
    r = _r(indice, _cit(None, "art1", apelido_desconhecido=True))
    assert (r.estado, r.erros) == (C.FORA_DA_BASE, ())


def test_rn402_1e_sem_diploma_e_t9_com_os_diplomas_possiveis(indice: IndiceBase) -> None:
    r = _r(indice, _cit(None, "art1"))
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T9,))
    assert r.candidatos == ("CC:art1", "CPC:art1")  # ordem da RN-101
    n = _cit(
        None,
        "art2",
        norma=NormaEscrita(TipoDiploma.LEI, 1, None),
        diplomas_possiveis=("CPC",),
    )
    r = _r(indice, n)
    assert (r.estado, r.erros, r.candidatos) == (C.DIVERGENTE, (T.T9,), ("CPC:art2",))


# --- Passo 2 e diploma não ingerido --------------------------------------------------------------


def test_rn402_2_diploma_revogado(indice: IndiceBase) -> None:
    for d in ("CC_1916", "CPC_1973"):
        r = _r(indice, _cit(d, "art9"))
        assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T6,)), d


def test_rn402_diploma_resolvido_e_nao_ingerido_fica_fora_da_base(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CDC", "art1"))
    assert (r.estado, r.erros, r.avisos) == (
        C.FORA_DA_BASE,
        (),
        (Aviso.VERIFICACAO_INCOMPLETA,),
    )


# --- Passo 3 ---------------------------------------------------------------------------------


def test_rn402_3a_hierarquia_impossivel_corrige_t7(indice: IndiceBase) -> None:
    n = _cit("CC", "art2.inc1", hierarquia_impossivel=True, caminho_alternativo="art2.par1")
    r = _r(indice, n)
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CORRIGIDA, (T.T7,), "CC:art2.par1")
    assert r.correcao is not None
    assert (r.correcao.motivo, r.correcao.dispositivo_id) == (T.T7, "CC:art2.par1")
    assert r.correcao.novo == "§ 1º do art. 2º do CC"
    assert r.correcao.original == n.citacao.trecho  # RN-502


def test_rn402_3a_texto_citado_tem_de_bater_com_a_leitura_correta(indice: IndiceBase) -> None:
    curto = _cinco(F_ART2_PAR1)
    n = _cit("CC", "art2.inc1", curto, hierarquia_impossivel=True, caminho_alternativo="art2.par1")
    assert _r(indice, n).estado is C.CORRIGIDA  # texto curto vale para confirmar
    n = replace(n, citacao=replace(n.citacao, texto_citado=F_OUTRO))
    r = _r(indice, n)  # não bate com a alternativa: segue para o 3b (texto do CPC:art1)
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CORRIGIDA, (T.T4,), "CPC:art1")


def test_rn402_3a_leitura_correta_revogada_e_divergente(indice: IndiceBase) -> None:
    n = _cit("CC", "art4.par1", hierarquia_impossivel=True, caminho_alternativo="art4.inc1")
    r = _r(indice, n)
    assert (r.estado, r.erros, r.candidatos) == (C.DIVERGENTE, (T.T7, T.T6), ("CC:art4.inc1",))


def test_rn402_3a_paragrafo_i_com_paragrafo_unico_nao_e_unica(indice: IndiceBase) -> None:
    n = _cit("CC", "art8.par1", hierarquia_impossivel=True, caminho_alternativo="art8.inc1")
    r = _r(indice, n)
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T2,))


def test_rn402_3b_texto_de_outro_artigo_corrige_t3(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art99", F_ART1_INC2))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CORRIGIDA, (T.T3,), "CC:art1.inc2")
    assert r.correcao is not None and r.correcao.novo == "inciso II do art. 1º do CC"
    assert "identificado pelo texto citado" in r.explicacao  # RN-506


def test_rn402_3b_texto_de_outro_diploma_corrige_t4(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art99", F_OUTRO))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CORRIGIDA, (T.T4,), "CPC:art1")
    assert "identificado pelo texto citado" in r.explicacao  # RN-506


def test_rn402_3b_mais_profundo_conta_e_ascendente_nao(indice: IndiceBase) -> None:
    # O trecho do inciso também está no texto integral do artigo: vale o inciso.
    r = _r(indice, _cit("CC", "art99", F_ART1_INC1))
    assert r.dispositivo_id == "CC:art1.inc1"


def test_rn402_3c_texto_so_de_diploma_revogado(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art99", F_ART4 + " antigo"))
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T4, T.T6))
    assert r.candidatos == ("CC_1916:art9",)


def test_rn402_3d_sem_texto_e_t2_com_vizinhos(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art99"))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T2,), None)
    assert r.candidatos == ("CC:art9", "CC:art8")  # RN-405: vizinhos, do mais próximo


def test_rn404_trecho_casa_so_palavras_inteiras(indice: IndiceBase) -> None:
    """ "aqua" não bate dentro de "aquario": sem isso, o 3b corrigiria para o art. 3º."""
    cortado = F_ART3[: F_ART3.index("aquario") + len("aqua")]
    r = _r(indice, _cit("CC", "art99", cortado))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T2,), None)
    assert _r(indice, _cit("CC", "art3", cortado)).estado is not C.CONFERIDA


def test_rn402_3a_texto_citado_vazio_depois_de_normalizar_nao_confirma(
    indice: IndiceBase,
) -> None:
    n = _cit(
        "CC", "art2.inc1", "§ 1º.", hierarquia_impossivel=True, caminho_alternativo="art2.par1"
    )
    assert _r(indice, n).estado is C.DIVERGENTE


def test_rn402_3c_so_vale_para_diploma_revogado(indice: IndiceBase) -> None:
    # F_ART4 está no CC:art4.inc1, que é de diploma vigente mas não está vigente na linha.
    r = _r(indice, _cit("CC", "art99", F_ART4))
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T2,))


def test_rn404_texto_curto_nao_procura_outro_dispositivo(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art99", _cinco(F_OUTRO)), min_palavras_texto_citado=6)
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T2,))
    r = _r(indice, _cit("CC", "art99", _cinco(F_OUTRO)), min_palavras_texto_citado=5)
    assert r.estado is C.CORRIGIDA


def test_rn406_texto_em_dois_dispositivos_nao_corrige(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art99", F_REPETIDA))
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T2,))
    assert r.candidatos[:2] == ("CC:art3", "CC:art5")


def test_rn402_bloqueio_por_bloco_de_alteracao(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art99", F_BLOCO))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T3,), None)
    assert r.candidatos == ("CC:art6", "CPC:art2")
    r = _r(indice, _cit("CC", "art1", F_BLOCO))  # passo 5b
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T3,), None)


def test_rn402_dispositivo_sem_id_canonico_fora_da_base(indice: IndiceBase) -> None:
    """RN-402 v1.6: sufixo encadeado (RN-302) vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA,
    mesmo com texto citado que existe na base (nunca CONFERIDA nem CORRIGIDA)."""
    for texto in (None, F_ART3):
        r = _r(indice, _cit("CC", None, texto, sufixo_encadeado=True))
        assert (r.estado, r.erros, r.avisos, r.correcao) == (
            C.FORA_DA_BASE,
            (),
            (Aviso.VERIFICACAO_INCOMPLETA,),
            None,
        )
        assert r.dispositivo_id is None and r.explicacao
    # O passo 2 vem antes: diploma revogado continua T6.
    r = _r(indice, _cit("CC_1916", None, sufixo_encadeado=True))
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T6,))


def test_rn402_bloqueio_por_estrutura_fora_do_padrao() -> None:
    """RN-402 v1.6: o achado é de estrutura fora do padrão (RN-105): sem correção."""
    indice = IndiceBase(replace(_repo(), estrutura={"CC:art3": "CC:art2.alia"}))
    r = _r(indice, _cit("CC", "art99", F_ART3))  # passo 3b
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T3,), None)
    assert r.candidatos == ("CC:art3",)
    r = _r(indice, _cit("CC", "art1", F_ART3))  # passo 5b
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T3,), None)
    assert r.candidatos == ("CC:art3",)
    r = _r(indice, _cit("CPC", "art1", F_ART3))  # T4
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T4,), None)
    # Sem a lista, o mesmo caso corrige (controle).
    r = _r(IndiceBase(_repo()), _cit("CC", "art99", F_ART3))
    assert r.estado is C.CORRIGIDA


def test_rn402_v17_bloqueio_do_ancestral_de_dispositivo_listado() -> None:
    indice = IndiceBase(replace(_repo(), estrutura={"CC:art1.inc1": "CC:art1.alia.inc1"}))
    citado = F_ART1 + " " + F_ART1_INC1  # o achado é o art. 1º, pai do listado
    for caminho in ("art99", "art2"):  # passos 3b e 5b
        r = _r(indice, _cit("CC", caminho, citado))
        assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T3,), None), caminho
        assert r.candidatos == ("CC:art1",)
    r = _r(IndiceBase(_repo()), _cit("CC", "art99", citado))  # controle
    assert r.estado is C.CORRIGIDA


def test_rn402_v17_citacao_de_estrutura_fora_do_padrao_fora_da_base() -> None:
    indice = IndiceBase(replace(_repo(), estrutura={"CC:art1.inc1": "CC:art1.alia.inc1"}))
    for caminho, texto in (
        ("art1.inc1", None),  # o listado
        ("art1.inc1", F_ART1_INC1),
        ("art1.alia.inc1", None),  # a posição na fonte
        ("art1.alia.inc1", F_ART3),
    ):
        r = _r(indice, _cit("CC", caminho, texto))
        assert (r.estado, r.erros, r.avisos, r.correcao) == (
            C.FORA_DA_BASE,
            (),
            (Aviso.VERIFICACAO_INCOMPLETA,),
            None,
        ), caminho
    assert _r(indice, _cit("CC", "art1.inc2")).estado is C.CONFERIDA  # vizinho não listado


def test_rn402_v17_passo_3a_nao_corrige_para_listado() -> None:
    indice = IndiceBase(replace(_repo(), estrutura={"CC:art1.inc2": "CC:art1.alia.inc2"}))
    n = _cit("CC", "art1.par2", hierarquia_impossivel=True, caminho_alternativo="art1.inc2")
    r = _r(indice, n)
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T7,), None)
    assert r.candidatos == ("CC:art1.inc2",)
    assert _r(IndiceBase(_repo()), n).estado is C.CORRIGIDA  # controle


def test_rn402_v17_duas_leituras_nao_corrige_para_listado() -> None:
    """Hierarquia impossível com as duas leituras na base e texto da leitura listada."""
    indice = IndiceBase(replace(_repo(), estrutura={"CC:art9.inc2": "CC:art9.alia.inc2"}))
    r = _r(indice, _duas(F_INC_NOVE))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T7,), None)
    assert r.candidatos == ("CC:art9.inc2",)
    assert "não existe" not in r.explicacao  # o escrito existe (RN-608: explicação fiel)
    assert _r(IndiceBase(_repo()), _duas(F_INC_NOVE)).estado is C.CORRIGIDA  # controle


def test_rn304_romano_invalido_e_t2(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", None, romano_invalido=True))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T2,), None)


# --- Passos 4 a 7 ----------------------------------------------------------------------------


def _duas(texto: str | None = None) -> CitacaoNormalizada:
    return _cit(
        "CC", "art9.par2", texto, hierarquia_impossivel=True, caminho_alternativo="art9.inc2"
    )


def test_rn402_duas_leituras_sem_texto_e_t7_divergente(indice: IndiceBase) -> None:
    r = _r(indice, _duas())
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T7,), None)
    assert r.candidatos == ("CC:art9.par2", "CC:art9.inc2")


def test_rn402_duas_leituras_texto_da_leitura_correta_corrige_t7(indice: IndiceBase) -> None:
    r = _r(indice, _duas(_cinco(F_INC_NOVE)))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CORRIGIDA, (T.T7,), "CC:art9.inc2")


def test_rn402_duas_leituras_texto_do_escrito_segue_os_passos(indice: IndiceBase) -> None:
    r = _r(indice, _duas(_cinco(F_PAR_NOVE)))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CONFERIDA, (), "CC:art9.par2")


def test_rn402_duas_leituras_texto_de_nenhuma_e_t7_divergente(indice: IndiceBase) -> None:
    r = _r(indice, _duas(F_OUTRO))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T7,), None)


def test_rn402_5c_palavras_inventadas_nao_corrigem(indice: IndiceBase) -> None:
    """Seção 12: três palavras oficiais entre quatro inventadas (M ÷ maior lado = 3/7)."""
    tres = " ".join(F_ART3.split()[1:4])
    r = _r(indice, _cit("CC", "art3", f"zebra listrada {tres} trovao distante"))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_4_dispositivo_revogado(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art4"))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.DIVERGENTE, (T.T6,), "CC:art4")
    assert "Lei nº 2/2010" in r.explicacao


def test_rn402_4_filho_de_revogado_tambem_e_t6(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art4.inc1", F_ART4))
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T6,))


def test_rn402_5a_texto_do_descendente_confere(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art1", F_ART1_INC2))
    assert (r.estado, r.dispositivo_id, r.dispositivo_trecho_id) == (
        C.CONFERIDA,
        "CC:art1",
        "CC:art1.inc2",
    )
    r = _r(indice, _cit("CC", "art1", "“" + F_ART1.capitalize() + ".”"))
    assert (r.estado, r.dispositivo_trecho_id) == (C.CONFERIDA, "CC:art1")


def test_rn402_5a_texto_curto_confirma_o_proprio(indice: IndiceBase) -> None:
    assert _r(indice, _cit("CC", "art3", "peixe")).estado is C.CONFERIDA


def test_rn402_5a_vem_antes_do_5b_no_trecho_repetido(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art5", F_REPETIDA))
    assert (r.estado, r.erros) == (C.CONFERIDA, ())


def test_rn402_5b_texto_de_outro_dispositivo_corrige(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art3", F_ART2_PAR1))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CORRIGIDA, (T.T3,), "CC:art2.par1")
    r = _r(indice, _cit("CC", "art3", F_OUTRO))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.CORRIGIDA, (T.T4,), "CPC:art1")


def test_rn402_5b_com_dois_outros_cai_no_5d(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art1", F_REPETIDA))
    assert (r.estado, r.erros, r.dispositivo_id) == (C.DIVERGENTE, (T.T5,), "CC:art1")
    assert r.candidatos[:2] == ("CC:art3", "CC:art5")


def test_rn402_5c_alteracao_leve_corrige_o_texto(indice: IndiceBase) -> None:
    palavras = F_ART3.split()
    leve = " ".join(palavras[:4] + palavras[5:])  # uma palavra interna removida
    r = _r(indice, _cit("CC", "art3", leve))
    assert (r.estado, r.erros, r.avisos) == (C.CORRIGIDA, (T.T5,), ())
    assert r.correcao is not None
    assert (r.correcao.original, r.correcao.novo, r.correcao.motivo) == (leve, F_ART3, T.T5)


def test_rn402_5c_com_alterado_por_leva_t6_e_redacao_alterada(indice: IndiceBase) -> None:
    palavras = F_ART2.split()
    leve = " ".join(palavras[:3] + palavras[4:])
    r = _r(indice, _cit("CC", "art2", leve))
    assert (r.estado, r.erros, r.avisos) == (
        C.CORRIGIDA,
        (T.T5, T.T6),
        (Aviso.REDACAO_ALTERADA,),
    )


def test_rn402_5c_trecho_que_atravessa_dispositivos_nao_corrige(indice: IndiceBase) -> None:
    """RN-503: o `novo` emendaria o artigo no inciso, sem o rótulo; isso não é texto oficial."""
    fim_do_caput = " ".join(F_ART1.split()[-5:])
    inicio_do_inciso = F_ART1_INC1.split()
    alterado = " ".join(inicio_do_inciso[:2] + inicio_do_inciso[3:6])
    r = _r(indice, _cit("CC", "art1", f"{fim_do_caput} {alterado}"))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_5c_exige_minimo_de_palavras(indice: IndiceBase) -> None:
    quase = "o peixe dourado nadava"
    r = _r(indice, _cit("CC", "art3", quase))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_5d_alteracao_pesada_e_divergente(indice: IndiceBase) -> None:
    pesada = "o peixe verde voa em quadrados sobre o telhado torto da cozinha velha"
    r = _r(indice, _cit("CC", "art3", pesada))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (T.T5,), None)


def test_rn402_5c_limiar_vem_da_config(indice: IndiceBase) -> None:
    palavras = F_ART3.split()
    leve = " ".join(palavras[:4] + palavras[5:])
    r = _r(indice, _cit("CC", "art3", leve), limiar_similaridade_t5=0.99)
    assert (r.estado, r.erros) == (C.DIVERGENTE, (T.T5,))


def test_rn402_6_sem_texto_citado_confere(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art1.inc1"))
    assert (r.estado, r.erros, r.dispositivo_id, r.avisos) == (
        C.CONFERIDA,
        (),
        "CC:art1.inc1",
        (),
    )


def test_rn303_caput_canonizado(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art1.cpt"))
    assert (r.estado, r.dispositivo_id) == (C.CONFERIDA, "CC:art1")


def test_rn402_7_alteracao_recente_conta_da_data_da_base(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", "art7"))
    assert (r.estado, r.avisos) == (C.CONFERIDA, (Aviso.ALTERACAO_RECENTE,))
    r = _r(indice, _cit("CC", "art7"), dias_alteracao_recente=100)
    assert r.avisos == ()


# --- RN-401, RN-503, RN-608 ------------------------------------------------------------------


def test_rn401_mesma_citacao_mesmo_resultado(indice: IndiceBase) -> None:
    n = _cit("CC", "art99", F_REPETIDA)
    assert _r(indice, n) == _r(indice, n)


def test_rn503_excecao_vira_divergente(
    indice: IndiceBase, caplog: pytest.LogCaptureFixture
) -> None:
    class Quebrada:
        def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
            raise RuntimeError("segredo do usuário")

    n = _cit(None, "art1", norma=NormaEscrita(TipoDiploma.LEI, 1, 2000))
    with caplog.at_level(logging.WARNING):
        r = Validador(indice, Quebrada(), Config()).validar(n)
    assert (r.estado, r.correcao) == (C.DIVERGENTE, None)
    assert "segredo" not in caplog.text  # RN-701


def test_rn503_dispositivo_ilegivel_e_divergente(indice: IndiceBase) -> None:
    r = _r(indice, _cit("CC", None, dispositivo_ilegivel=True))
    assert (r.estado, r.erros, r.correcao) == (C.DIVERGENTE, (), None)


def test_rn605_rn608_templates_sem_vocabulario_proibido() -> None:
    for t in templates():
        for proibido in ("garantido", "100%", "validado juridicamente", "sem erros"):
            assert proibido not in t.lower()


def test_rn608_explicacao_tem_ate_200_caracteres(indice: IndiceBase) -> None:
    longa = "Lei nº 1/2000 " * 30
    d = replace(indice.dispositivos["CC:art4"], revogado_por=longa)
    indice.dispositivos["CC:art4"] = d
    try:
        r = _r(indice, _cit("CC", "art4"))
    finally:
        indice.dispositivos["CC:art4"] = replace(d, revogado_por="Lei nº 2/2010")
    assert len(r.explicacao) <= LIMITE


# --- v1.6 na base real ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def indice_real() -> IndiceBase:
    from ipsis.base.repositorio import SqliteRepositorio
    from tests.conftest import DIR_BASE

    return IndiceBase(SqliteRepositorio.construir(DIR_BASE))


def test_rn402_v16_casos_da_revisao_na_base_real(indice_real: IndiceBase) -> None:
    """CP, art. 359-M-A (sufixo encadeado) e CLT, art. 652 (incisos da alínea a). O texto citado
    vem da base, nunca digitado (RN-806)."""
    from ipsis.citations.extracao import extrair_por_regra
    from ipsis.citations.normalizacao import normalizar

    v = _validador(indice_real, consulta=None)
    (c,) = extrair_por_regra("O art. 359-M-A do CP diz.")
    r = v.validar(normalizar(c, hoje=BASE))
    assert (r.estado, r.avisos) == (C.FORA_DA_BASE, (Aviso.VERIFICACAO_INCOMPLETA,))
    vizinho = indice_real.dispositivos["CP:art359N"].texto
    for escrito in ("359-M–A", "359-M -A", "359-M-AB"):  # nunca CORRIGIDA para o vizinho
        (c,) = extrair_por_regra(f"O CP, art. {escrito}, diz “{vizinho}”.")
        r = v.validar(normalizar(c, hoje=BASE))
        assert (r.estado, r.correcao) == (C.FORA_DA_BASE, None), escrito
    assert set(indice_real.estrutura_fora_do_padrao) == {f"CLT:art652.inc{i}" for i in range(1, 6)}
    d = indice_real.dispositivos
    inc1, inc2 = d["CLT:art652.inc1"].texto, d["CLT:art652.inc2"].texto
    alia = d["CLT:art652.alia"].texto
    casos = [  # (escrito, texto citado, estado, erros, candidatos)
        ("art. 652, alínea a", inc1, C.DIVERGENTE, (T.T3,), ("CLT:art652.inc1",)),
        ("art. 652, alínea a", f"{alia} {inc1}", C.DIVERGENTE, (T.T3,), ("CLT:art652",)),
        ("art. 652, alínea a", f"{inc1} {inc2}", C.DIVERGENTE, (T.T3,), ("CLT:art652",)),
        ("art. 652, § II", None, C.DIVERGENTE, (T.T7,), ("CLT:art652.inc2",)),
        ("art. 652, alínea a, inciso I", None, C.FORA_DA_BASE, (), ()),
        ("art. 652, alínea a, inciso I", f"{alia} {inc1}", C.FORA_DA_BASE, (), ()),
        ("art. 652, I", None, C.FORA_DA_BASE, (), ()),
        ("inciso I da alínea a do art. 652", None, C.FORA_DA_BASE, (), ()),
    ]
    for escrito, texto, estado, erros, candidatos in casos:
        aspas = f" “{texto}”" if texto else ""
        (c,) = extrair_por_regra(f"O {escrito}, da CLT diz{aspas}.")
        r = v.validar(normalizar(c, hoje=BASE))
        assert (r.estado, r.erros, r.correcao) == (estado, erros, None), (escrito, texto)
        assert r.candidatos[: len(candidatos)] == candidatos, (escrito, texto)
