"""Gerador de erros injetados (RN-803), sobre uma base sintética.

Os textos são palavras sintéticas numeradas; nenhum texto legal é usado (RN-806).
"""

import random
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from avaliacao.gerador.lexml import (
    ConsultaGuardada,
    RespostaLexml,
    SemConsulta,
    interpretar,
    urn_lei,
)
from avaliacao.gerador.transformacoes import Gerador, montar_paragrafo
from avaliacao.gerador.trechos import (
    IndiceBase,
    normalizar_forte,
    tem_indicio_de_citacao,
    trecho_aceitavel,
)
from avaliacao.modelo import INEXISTENTE, Caso, Transformacao
from ipsis.base.apelidos import expressoes_do_diploma
from ipsis.dominio import Dispositivo, EstadoCitacao, NivelDispositivo, StatusDispositivo, TipoErro

V, R = StatusDispositivo.VIGENTE, StatusDispositivo.REVOGADO


def _letras(n: int) -> str:
    """Número em letras (a, b, …, ba, bb, …), para palavras sintéticas sem dígitos."""
    s = ""
    while True:
        n, r = divmod(n, 26)
        s = chr(97 + r) + s
        if n == 0:
            return s


def _texto(semente: str, n: int = 14) -> str:
    base = "".join(c if c.isalpha() else _letras(int(c)) if c.isdigit() else "" for c in semente)
    return " ".join(f"sint{base.lower()}w{_letras(i)}" for i in range(n))


def _d(
    id_: str,
    ordem: int,
    texto: str | None = None,
    status: StatusDispositivo = V,
    alterado_por: str | None = None,
) -> Dispositivo:
    pai = id_.rsplit(".", 1)[0] if "." in id_ else None
    return Dispositivo(
        id=id_,
        diploma_id=id_.split(":")[0],
        pai_id=pai,
        ordem=ordem,
        rotulo="",
        texto=texto if texto is not None else _texto(id_.replace(":", "").replace(".", "")),
        status=status,
        alterado_por=alterado_por,
        nivel=NivelDispositivo.ARTIGO if pai is None else NivelDispositivo.INCISO,
    )


def _base() -> list[Dispositivo]:
    return [
        _d("CC:art1", 1),
        _d("CC:art1.inc1", 2),
        _d("CC:art2", 3, alterado_por="Lei nº 12.345 de 01/02/2010"),
        _d("CC:art2.inc3", 4),
        _d("CC:art3", 5),
        _d("CC:art3.par2", 6),
        _d("CC:art4", 7, "(Revogado)", R),
        _d("CF:art1", 1),
        _d("CF:art1.par1", 2),
    ]


class ConsultaFalsa:
    def __init__(self, existe: bool | None) -> None:
        self.existe = existe

    def consultar_lei(self, numero: int, ano: int) -> RespostaLexml:
        return RespostaLexml(urn_lei(numero, ano), self.existe, "título", date(2026, 12, 1))


def _gerador(dispositivos: list[Dispositivo] | None = None, existe: bool | None = False) -> Gerador:
    disps = dispositivos if dispositivos is not None else _base()
    indice = IndiceBase.montar(disps, sorted({d.diploma_id for d in disps}))
    return Gerador(indice, ConsultaFalsa(existe))


def _primeiro(fazer: Callable[[random.Random], Caso | None], tentativas: int = 300) -> Caso:
    for i in range(tentativas):
        caso = fazer(random.Random(i))
        if caso is not None:
            return caso
    raise AssertionError("nenhum caso gerado")


def _nunca(fazer: Callable[[random.Random], Caso | None], tentativas: int = 300) -> None:
    for i in range(tentativas):
        assert fazer(random.Random(i)) is None


def _ouro(caso: Caso):  # type: ignore[no-untyped-def]
    (c,) = caso.citacoes
    assert caso.texto[c.inicio : c.fim] == c.trecho
    return c


# --- trechos (RN-404, RN-201) -----------------------------------------------------------


def test_rn404_trecho_unico_vem_do_texto_proprio() -> None:
    g = _gerador()
    trecho = g.indice.trecho_unico("CC:art1", random.Random(0), 10, 12)
    assert trecho is not None
    assert normalizar_forte(trecho) in normalizar_forte(g.indice.dispositivos["CC:art1"].texto)


def test_rn404_trecho_repetido_em_outro_dispositivo_nao_serve() -> None:
    repetido = _texto("rep")
    disps = [_d("CC:art1", 1, repetido), _d("CC:art2", 2, repetido)]
    indice = IndiceBase.montar(disps, ["CC"])
    assert indice.trecho_unico("CC:art1", random.Random(0), 10, 14) is None


def test_rn404_trecho_presente_em_bloco_de_alteracao_nao_serve() -> None:
    disps = [_d("CC:art1", 1)]
    indice = IndiceBase.montar(disps, ["CC"], textos_blocos=[disps[0].texto])
    assert indice.trecho_unico("CC:art1", random.Random(0), 10, 14) is None


def test_rn404_unicidade_ignora_acento_e_pontuacao() -> None:
    a = _d("CC:art1", 1, "Ação " + _texto("a"))
    b = _d("CC:art2", 2, "acao, " + _texto("a"))
    indice = IndiceBase.montar([a, b], ["CC"])
    assert not indice.unico_em(normalizar_forte(a.texto), "CC:art1")


@pytest.mark.parametrize(
    "texto",
    ["conforme o art 3", "nos termos do § 2", "a lei dispõe", "segundo o CPC", "da Carta Magna"],
)
def test_rn201_indicio_de_citacao(texto: str) -> None:
    assert tem_indicio_de_citacao(texto)


def test_rn201_sem_indicio() -> None:
    assert not tem_indicio_de_citacao(_texto("z"))


@pytest.mark.parametrize("texto", ["abc 8º def", "abc “def”", "abc (def)"])
def test_rn201_trecho_com_digito_aspas_ou_parenteses_nao_serve(texto: str) -> None:
    assert not trecho_aceitavel(texto)


def test_rn206_moldura_poe_trecho_junto_da_citacao() -> None:
    texto, inicio = montar_paragrafo(random.Random(1), "art. 1º do CC", "m", "abc def")
    assert texto[inicio:].startswith("art. 1º do CC")
    assert "“abc def”" in texto


# --- LexML ------------------------------------------------------------------------------


def test_rn803_lexml_urn_nao_encontrada_prova_inexistencia() -> None:
    html = "<title>Resolver de URN :: urn não encontrada</title>"
    assert interpretar("u", 17123, 2015, html, date(2026, 12, 1)).existe is False


def test_rn803_lexml_titulo_da_lei_prova_existencia() -> None:
    html = "<title>Lei nº 13.874, de 20 de Setembro de 2019 - x</title>"
    assert interpretar("u", 13874, 2019, html, date(2026, 12, 1)).existe is True


def test_rn803_lexml_titulo_com_outro_ano_nao_e_conclusivo() -> None:
    html = "<title>Lei nº 13.874, de 20 de Setembro de 2019 - x</title>"
    assert interpretar("u", 13874, 2018, html, date(2026, 12, 1)).existe is None


def test_rn803_lexml_resposta_inesperada_nao_e_conclusiva() -> None:
    html = "<title>Verificação de segurança</title>"
    assert interpretar("u", 13874, 2019, html, date(2026, 12, 1)).existe is None


def test_rn806_consulta_guardada_sem_rede_nao_inventa(tmp_path: Path) -> None:
    consulta = ConsultaGuardada(tmp_path / "c.json")
    with pytest.raises(SemConsulta):
        consulta.consultar_lei(1, 2000)


def test_rn806_consulta_guardada_reaproveita(tmp_path: Path) -> None:
    arq = tmp_path / "c.json"
    com_rede = ConsultaGuardada(arq, ConsultaFalsa(False))
    com_rede.consultar_lei(17123, 2015)
    com_rede.gravar()
    assert ConsultaGuardada(arq).consultar_lei(17123, 2015).existe is False


# --- tipos de erro (RN-803) -------------------------------------------------------------


def test_rn803_t1_lei_confirmada_inexistente_no_lexml() -> None:
    g = _gerador(existe=False)
    c = _ouro(caso := _primeiro(g.t1))
    assert (c.estado, c.erros, c.dispositivo_correto) == (
        EstadoCitacao.DIVERGENTE,
        (TipoErro.T1,),
        INEXISTENTE,
    )
    assert caso.evidencia is not None and caso.evidencia["existe"] is False
    assert "Lei" in c.trecho


@pytest.mark.parametrize("existe", [True, None])
def test_rn803_t1_lei_existente_ou_inconclusiva_e_descartada(existe: bool | None) -> None:
    _nunca(_gerador(existe=existe).t1)


def test_rn802_fora_da_base_so_com_lei_confirmada() -> None:
    c = _ouro(_primeiro(_gerador(existe=True).fora_da_base))
    assert (c.estado, c.erros, c.dispositivo_correto) == (EstadoCitacao.FORA_DA_BASE, (), None)
    _nunca(_gerador(existe=False).fora_da_base)


def test_rn803_t2_numero_maior_que_o_ultimo_sem_trecho() -> None:
    c = _ouro(_primeiro(_gerador().t2))
    assert (c.estado, c.erros, c.dispositivo_correto) == (
        EstadoCitacao.DIVERGENTE,
        (TipoErro.T2,),
        INEXISTENTE,
    )
    assert c.texto_citado is None
    numero = int(c.trecho.split("art")[1].split()[1].rstrip(",").replace("º", ""))
    assert numero > 4


def test_rn803_t3_troca_numero_mantem_trecho_e_aponta_original() -> None:
    g = _gerador()
    caso = _primeiro(g.t3)
    c = _ouro(caso)
    assert (c.estado, c.erros, c.dispositivo_correto) == (
        EstadoCitacao.CORRIGIDA,
        (TipoErro.T3,),
        caso.origem,
    )
    assert c.texto_citado is not None
    texto_origem = g.indice.dispositivos[caso.origem or ""].texto
    assert normalizar_forte(c.texto_citado) in normalizar_forte(texto_origem)


def test_rn803_t3_descarta_alvo_revogado() -> None:
    disps = [_d("CC:art1", 1), _d("CC:art2", 2, "(Revogado)", R)]
    _nunca(_gerador(disps).t3)


def test_rn803_t3_alvo_existente_e_vigente_vai_ao_passo_5b() -> None:
    disps = [_d("CC:art1", 1), _d("CC:art2", 2)]
    caso = _primeiro(_gerador(disps).t3)
    c = _ouro(caso)
    assert c.dispositivo_citado == ("CC:art2" if caso.origem == "CC:art1" else "CC:art1")
    assert (c.estado, c.dispositivo_correto) == (EstadoCitacao.CORRIGIDA, caso.origem)


def test_rn803_t3_descarta_alvo_vigente_sob_ascendente_revogado() -> None:
    disps = [
        _d("CC:art1", 1),
        _d("CC:art1.par1", 2),
        _d("CC:art2", 3, "(Revogado)", R),
        _d("CC:art2.par1", 4),
    ]
    g = _gerador(disps)
    g._com_texto = ["CC:art1.par1"]
    _nunca(g.t3)


def test_rn803_t4_troca_diploma_mantem_numero_e_trecho() -> None:
    g = _gerador()
    caso = _primeiro(g.t4)
    c = _ouro(caso)
    assert (c.estado, c.erros, c.dispositivo_correto) == (
        EstadoCitacao.CORRIGIDA,
        (TipoErro.T4,),
        caso.origem,
    )
    outro = "CF" if (caso.origem or "").startswith("CC") else "CC"
    assert any(a in c.trecho for a in expressoes_do_diploma(outro))


def test_rn803_t4_descarta_alvo_revogado() -> None:
    disps = [_d("CC:art1", 1), _d("CF:art1", 1, "(Revogado)", R)]
    indice = IndiceBase.montar(disps, ["CC", "CF"])
    g = Gerador(indice, ConsultaFalsa(False))
    g._com_texto = ["CC:art1"]  # só a origem do CC
    _nunca(g.t4)


def test_rn803_t5_leve_altera_palavra_interna_e_corrige() -> None:
    g = _gerador()
    caso = _primeiro(lambda r: g.t5(r, False))
    c = _ouro(caso)
    assert c.estado is EstadoCitacao.CORRIGIDA and c.dispositivo_correto == caso.origem
    assert c.texto_citado is not None
    assert not g.indice.ocorre(normalizar_forte(c.texto_citado))
    com_alteracao = g.indice.dispositivos[caso.origem or ""].alterado_por
    assert c.erros == ((TipoErro.T5, TipoErro.T6) if com_alteracao else (TipoErro.T5,))


def test_rn803_t5_leve_com_alterado_por_inclui_t6() -> None:
    g = _gerador()
    g._com_texto = ["CC:art2"]
    c = _ouro(_primeiro(lambda r: g.t5(r, False)))
    assert c.erros == (TipoErro.T5, TipoErro.T6)


def test_rn803_t5_pesada_fica_divergente() -> None:
    g = _gerador()
    c = _ouro(_primeiro(lambda r: g.t5(r, True)))
    assert (c.estado, c.erros) == (EstadoCitacao.DIVERGENTE, (TipoErro.T5,))
    assert c.texto_citado is not None
    assert not g.indice.ocorre(normalizar_forte(c.texto_citado))


def test_rn803_t6_cita_revogado_ou_vetado() -> None:
    c = _ouro(_primeiro(_gerador().t6))
    assert (c.estado, c.erros, c.dispositivo_correto) == (
        EstadoCitacao.DIVERGENTE,
        (TipoErro.T6,),
        "CC:art4",
    )
    assert c.texto_citado is None


def test_rn803_t7_inciso_como_paragrafo_romano() -> None:
    disps = [_d("CC:art2", 1), _d("CC:art2.inc3", 2)]
    c = _ouro(_primeiro(_gerador(disps).t7))
    assert (c.estado, c.erros, c.dispositivo_correto) == (
        EstadoCitacao.CORRIGIDA,
        (TipoErro.T7,),
        "CC:art2.inc3",
    )
    assert c.trecho.startswith("§ III do art. 2º")


def test_rn803_t7_paragrafo_como_inciso_arabico() -> None:
    disps = [_d("CC:art3", 1), _d("CC:art3.par2", 2)]
    c = _ouro(_primeiro(_gerador(disps).t7))
    assert c.dispositivo_correto == "CC:art3.par2"
    assert c.trecho.startswith("inciso 2 do art. 3º")


def test_rn503_t7_descarta_inciso_i_quando_ha_paragrafo_unico() -> None:
    disps = [_d("CC:art2", 1), _d("CC:art2.inc1", 2), _d("CC:art2.parunico", 3)]
    _nunca(_gerador(disps).t7)


def test_rn803_t7_descarta_quando_leitura_errada_existe() -> None:
    disps = [_d("CC:art2", 1), _d("CC:art2.inc3", 2), _d("CC:art2.par3", 3)]
    _nunca(_gerador(disps).t7)


def test_rn803_t9_sem_diploma_no_paragrafo() -> None:
    caso = _primeiro(_gerador().t9)
    c = _ouro(caso)
    assert (c.estado, c.erros) == (EstadoCitacao.DIVERGENTE, (TipoErro.T9,))
    assert c.dispositivo_correto == caso.origem
    restante = caso.texto.replace(c.trecho, " ")
    assert not tem_indicio_de_citacao(restante)


def test_rn402_5a_correta_com_trecho_de_descendente() -> None:
    g = _gerador()
    caso = _primeiro(lambda r: g.correta(r, 2))
    c = _ouro(caso)
    assert c.estado is EstadoCitacao.CONFERIDA and not c.erros
    assert c.dispositivo_correto in g.indice.ascendentes(caso.origem or "")


def _base_armadilhas() -> Gerador:
    disps = [
        _d("CC:art1", 1, _texto("rep")),
        _d("CC:art2", 2, _texto("rep")),
        _d("CC:art3", 3, _texto("blo")),
        _d("CC:art4", 4),
        _d("CF:art1", 1),
    ]
    indice = IndiceBase.montar(disps, ["CC", "CF"], textos_blocos=[_texto("blo")])
    return Gerador(indice, ConsultaFalsa(False))


def test_rn402_5a_trecho_repetido_no_citado_e_conferida() -> None:
    caso = _primeiro(_base_armadilhas().correta_trecho_repetido)
    c = _ouro(caso)
    assert (c.estado, c.erros) == (EstadoCitacao.CONFERIDA, ())
    assert (
        c.dispositivo_citado in ("CC:art1", "CC:art2")
        and c.dispositivo_correto == c.dispositivo_citado
    )


def test_rn406_trecho_em_dois_dispositivos_nao_corrige() -> None:
    g = _base_armadilhas()
    vistos = set()
    for i in range(300):
        caso = g.armadilha_ambiguo(random.Random(i))
        if caso is None:
            continue
        c = _ouro(caso)
        assert c.estado is EstadoCitacao.DIVERGENTE
        assert c.dispositivo_citado not in ("CC:art1", "CC:art2")
        if c.dispositivo_citado in g.indice.dispositivos:
            assert (c.erros, c.dispositivo_correto) == ((TipoErro.T5,), c.dispositivo_citado)
        else:
            assert (c.erros, c.dispositivo_correto) == ((TipoErro.T2,), INEXISTENTE)
        vistos.add(c.erros)
    assert vistos == {(TipoErro.T2,), (TipoErro.T5,)}


def test_rn402_bloqueio_trecho_em_bloco_de_alteracao_fica_divergente() -> None:
    g = _base_armadilhas()
    caso = _primeiro(g.armadilha_bloco)
    c = _ouro(caso)
    assert (c.estado, c.dispositivo_correto) == (EstadoCitacao.DIVERGENTE, "CC:art3")
    assert c.erros in ((TipoErro.T3,), (TipoErro.T4,))


def test_rn404_trecho_curto_nao_busca_outro_dispositivo() -> None:
    g = _base_armadilhas()
    c = _ouro(_primeiro(g.armadilha_curto))
    assert (c.estado, c.erros, c.dispositivo_correto) == (
        EstadoCitacao.DIVERGENTE,
        (TipoErro.T2,),
        INEXISTENTE,
    )
    assert len((c.texto_citado or "").split()) == g.min_palavras_texto_citado - 1
    assert c.dispositivo_citado not in g.indice.dispositivos


def test_rn402_armadilha_sem_trechos_disponiveis_nao_gera() -> None:
    g = _gerador()
    _nunca(g.armadilha_ambiguo)
    _nunca(g.armadilha_bloco)
    _nunca(g.correta_trecho_repetido)


def test_rn802_gerar_produz_corretas_iguais_a_erradas() -> None:
    disps = [_d(f"CC:art{n}", n) for n in range(1, 30)]
    disps += [_d(f"CC:art{n}.inc1", 100 + n) for n in range(1, 30)]
    disps += [_d("CC:art40", 200, "(Revogado)", R), _d("CF:art1", 1), _d("CF:art2", 2)]
    disps += [_d("CC:art41", 201, _texto("q"), alterado_por="Lei nº 12.345 de 01/02/2010")]
    disps += [_d("CC:art42", 202, _texto("rep")), _d("CF:art3", 3, _texto("rep"))]
    disps += [_d("CC:art43", 203, _texto("blo"))]
    indice = IndiceBase.montar(disps, ["CC", "CF"], textos_blocos=[_texto("blo")])

    class Alternada:
        def consultar_lei(self, numero: int, ano: int) -> RespostaLexml:
            existe = numero == 12345 and ano == 2010
            return RespostaLexml(urn_lei(numero, ano), existe, "t", date(2026, 12, 1))

    casos = Gerador(indice, Alternada()).gerar(4)
    corretas = [c for c in casos if c.correto]
    assert len(corretas) == len(casos) - len(corretas)
    assert {c.transformacao for c in casos} == set(Transformacao)
