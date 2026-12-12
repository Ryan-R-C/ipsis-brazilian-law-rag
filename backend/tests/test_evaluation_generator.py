"""Gerador de erros injetados (RN-803), sobre uma base sintética.

Os textos são palavras sintéticas numeradas; nenhum texto legal é usado (RN-806).
"""

import random
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pytest

from evaluation.generator.passages import (
    GeneratorIndex,
    acceptable_quote,
    has_citation_cue,
    strong_normalize,
)
from evaluation.generator.transformations import Generator, build_paragraph
from evaluation.model import NONEXISTENT, Case, Transformation
from ipsis.base.aliases import statute_expressions
from ipsis.base.lexml import (
    LexmlAnswer,
    MissingLookup,
    StoredLookup,
    interpret,
    law_urn,
)
from ipsis.domain import CitationState, ErrorType, Provision, ProvisionLevel, ProvisionStatus
from tests.conftest import ConsultaLexmlFalsa

V, R = ProvisionStatus.IN_FORCE, ProvisionStatus.REPEALED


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
    status: ProvisionStatus = V,
    amended_by: str | None = None,
) -> Provision:
    pai = id_.rsplit(".", 1)[0] if "." in id_ else None
    return Provision(
        id=id_,
        statute_id=id_.split(":")[0],
        parent_id=pai,
        order=ordem,
        label="",
        text=texto if texto is not None else _texto(id_.replace(":", "").replace(".", "")),
        status=status,
        amended_by=amended_by,
        level=ProvisionLevel.ARTICLE if pai is None else ProvisionLevel.CLAUSE,
    )


def _base() -> list[Provision]:
    return [
        _d("CC:art1", 1),
        _d("CC:art1.inc1", 2),
        _d("CC:art2", 3, amended_by="Lei nº 12.345 de 01/02/2010"),
        _d("CC:art2.inc3", 4),
        _d("CC:art3", 5),
        _d("CC:art3.par2", 6),
        _d("CC:art4", 7, "(Revogado)", R),
        _d("CF:art1", 1),
        _d("CF:art1.par1", 2),
    ]


def _gerador(dispositivos: list[Provision] | None = None, existe: bool | None = False) -> Generator:
    disps = dispositivos if dispositivos is not None else _base()
    indice = GeneratorIndex.build(disps, sorted({d.statute_id for d in disps}))
    return Generator(indice, ConsultaLexmlFalsa(existe))


def _primeiro(fazer: Callable[[random.Random], Case | None], tentativas: int = 300) -> Case:
    for i in range(tentativas):
        caso = fazer(random.Random(i))
        if caso is not None:
            return caso
    raise AssertionError("nenhum caso gerado")


def _nunca(fazer: Callable[[random.Random], Case | None], tentativas: int = 300) -> None:
    for i in range(tentativas):
        assert fazer(random.Random(i)) is None


def _ouro(caso: Case):  # type: ignore[no-untyped-def]
    (c,) = caso.citations
    assert caso.text[c.start : c.end] == c.span
    return c


# --- trechos (RN-404, RN-201) -----------------------------------------------------------


def test_rn404_trecho_unico_vem_do_texto_proprio() -> None:
    g = _gerador()
    trecho = g.index.unique_quote("CC:art1", random.Random(0), 10, 12)
    assert trecho is not None
    assert strong_normalize(trecho) in strong_normalize(g.index.provisions["CC:art1"].text)


def test_rn404_trecho_repetido_em_outro_dispositivo_nao_serve() -> None:
    repetido = _texto("rep")
    disps = [_d("CC:art1", 1, repetido), _d("CC:art2", 2, repetido)]
    indice = GeneratorIndex.build(disps, ["CC"])
    assert indice.unique_quote("CC:art1", random.Random(0), 10, 14) is None


def test_rn404_trecho_presente_em_bloco_de_alteracao_nao_serve() -> None:
    disps = [_d("CC:art1", 1)]
    indice = GeneratorIndex.build(disps, ["CC"], block_texts=[disps[0].text])
    assert indice.unique_quote("CC:art1", random.Random(0), 10, 14) is None


def test_rn404_unicidade_ignora_acento_e_pontuacao() -> None:
    a = _d("CC:art1", 1, "Ação " + _texto("a"))
    b = _d("CC:art2", 2, "acao, " + _texto("a"))
    indice = GeneratorIndex.build([a, b], ["CC"])
    assert not indice.unique_in(strong_normalize(a.text), "CC:art1")


@pytest.mark.parametrize(
    "texto",
    ["conforme o art 3", "nos termos do § 2", "a lei dispõe", "segundo o CPC", "da Carta Magna"],
)
def test_rn201_indicio_de_citacao(texto: str) -> None:
    assert has_citation_cue(texto)


def test_rn201_sem_indicio() -> None:
    assert not has_citation_cue(_texto("z"))


@pytest.mark.parametrize("texto", ["abc 8º def", "abc “def”", "abc (def)"])
def test_rn201_trecho_com_digito_aspas_ou_parenteses_nao_serve(texto: str) -> None:
    assert not acceptable_quote(texto)


def test_rn206_moldura_poe_trecho_junto_da_citacao() -> None:
    texto, inicio = build_paragraph(random.Random(1), "art. 1º do CC", "m", "abc def")
    assert texto[inicio:].startswith("art. 1º do CC")
    assert "“abc def”" in texto


# --- LexML ------------------------------------------------------------------------------


def test_rn803_lexml_urn_nao_encontrada_prova_inexistencia() -> None:
    html = "<title>Resolver de URN :: urn não encontrada</title>"
    assert interpret("u", 17123, 2015, html, date(2026, 12, 1)).exists is False


def test_rn803_lexml_titulo_da_lei_prova_existencia() -> None:
    html = "<title>Lei nº 13.874, de 20 de Setembro de 2019 - x</title>"
    assert interpret("u", 13874, 2019, html, date(2026, 12, 1)).exists is True


def test_rn803_lexml_titulo_com_outro_ano_nao_e_conclusivo() -> None:
    html = "<title>Lei nº 13.874, de 20 de Setembro de 2019 - x</title>"
    assert interpret("u", 13874, 2018, html, date(2026, 12, 1)).exists is None


def test_rn803_lexml_resposta_inesperada_nao_e_conclusiva() -> None:
    html = "<title>Verificação de segurança</title>"
    assert interpret("u", 13874, 2019, html, date(2026, 12, 1)).exists is None


def test_rn806_consulta_guardada_sem_rede_nao_inventa(tmp_path: Path) -> None:
    consulta = StoredLookup(tmp_path / "c.json")
    with pytest.raises(MissingLookup):
        consulta.query_law(1, 2000)


def test_rn806_consulta_guardada_reaproveita(tmp_path: Path) -> None:
    arq = tmp_path / "c.json"
    com_rede = StoredLookup(arq, ConsultaLexmlFalsa(False))
    com_rede.query_law(17123, 2015)
    com_rede.save()
    assert StoredLookup(arq).query_law(17123, 2015).exists is False


# --- tipos de erro (RN-803) -------------------------------------------------------------


def test_rn803_t1_lei_confirmada_inexistente_no_lexml() -> None:
    g = _gerador(existe=False)
    c = _ouro(caso := _primeiro(g.t1))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T1,),
        NONEXISTENT,
    )
    assert caso.evidence is not None and caso.evidence["existe"] is False
    assert "Lei" in c.span


@pytest.mark.parametrize("existe", [True, None])
def test_rn803_t1_lei_existente_ou_inconclusiva_e_descartada(existe: bool | None) -> None:
    _nunca(_gerador(existe=existe).t1)


def test_rn802_fora_da_base_so_com_lei_confirmada() -> None:
    c = _ouro(_primeiro(_gerador(existe=True).out_of_base))
    assert (c.state, c.errors, c.correct_provision) == (CitationState.FORA_DA_BASE, (), None)
    _nunca(_gerador(existe=False).out_of_base)


def test_rn803_t2_numero_maior_que_o_ultimo_sem_trecho() -> None:
    c = _ouro(_primeiro(_gerador().t2))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T2,),
        NONEXISTENT,
    )
    assert c.quoted_text is None
    numero = int(c.span.split("art")[1].split()[1].rstrip(",").replace("º", ""))
    assert numero > 4


def test_rn803_t3_troca_numero_mantem_trecho_e_aponta_original() -> None:
    g = _gerador()
    caso = _primeiro(g.t3)
    c = _ouro(caso)
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.CORRIGIDA,
        (ErrorType.T3,),
        caso.origin,
    )
    assert c.quoted_text is not None
    texto_origem = g.index.provisions[caso.origin or ""].text
    assert strong_normalize(c.quoted_text) in strong_normalize(texto_origem)


def test_rn803_t3_descarta_alvo_revogado() -> None:
    disps = [_d("CC:art1", 1), _d("CC:art2", 2, "(Revogado)", R)]
    _nunca(_gerador(disps).t3)


def test_rn803_t3_alvo_existente_e_vigente_vai_ao_passo_5b() -> None:
    disps = [_d("CC:art1", 1), _d("CC:art2", 2)]
    caso = _primeiro(_gerador(disps).t3)
    c = _ouro(caso)
    assert c.cited_provision == ("CC:art2" if caso.origin == "CC:art1" else "CC:art1")
    assert (c.state, c.correct_provision) == (CitationState.CORRIGIDA, caso.origin)


def test_rn803_t3_descarta_alvo_vigente_sob_ascendente_revogado() -> None:
    disps = [
        _d("CC:art1", 1),
        _d("CC:art1.par1", 2),
        _d("CC:art2", 3, "(Revogado)", R),
        _d("CC:art2.par1", 4),
    ]
    g = _gerador(disps)
    g._with_text = ["CC:art1.par1"]
    _nunca(g.t3)


def test_rn803_t4_troca_diploma_mantem_numero_e_trecho() -> None:
    g = _gerador()
    caso = _primeiro(g.t4)
    c = _ouro(caso)
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.CORRIGIDA,
        (ErrorType.T4,),
        caso.origin,
    )
    outro = "CF" if (caso.origin or "").startswith("CC") else "CC"
    assert any(a in c.span for a in statute_expressions(outro))


def test_rn803_t4_descarta_alvo_revogado() -> None:
    disps = [_d("CC:art1", 1), _d("CF:art1", 1, "(Revogado)", R)]
    indice = GeneratorIndex.build(disps, ["CC", "CF"])
    g = Generator(indice, ConsultaLexmlFalsa(False))
    g._with_text = ["CC:art1"]  # só a origem do CC
    _nunca(g.t4)


def test_rn803_t5_leve_altera_palavra_interna_e_corrige() -> None:
    g = _gerador()
    caso = _primeiro(lambda r: g.t5(r, False))
    c = _ouro(caso)
    assert c.state is CitationState.CORRIGIDA and c.correct_provision == caso.origin
    assert c.quoted_text is not None
    assert not g.index.occurs(strong_normalize(c.quoted_text))
    com_alteracao = g.index.provisions[caso.origin or ""].amended_by
    assert c.errors == ((ErrorType.T5, ErrorType.T6) if com_alteracao else (ErrorType.T5,))


def test_rn803_t5_leve_com_alterado_por_inclui_t6() -> None:
    g = _gerador()
    g._with_text = ["CC:art2"]
    c = _ouro(_primeiro(lambda r: g.t5(r, False)))
    assert c.errors == (ErrorType.T5, ErrorType.T6)


def test_rn803_t5_pesada_fica_divergente() -> None:
    g = _gerador()
    c = _ouro(_primeiro(lambda r: g.t5(r, True)))
    assert (c.state, c.errors) == (CitationState.DIVERGENTE, (ErrorType.T5,))
    assert c.quoted_text is not None
    assert not g.index.occurs(strong_normalize(c.quoted_text))


def test_rn803_t6_cita_revogado_ou_vetado() -> None:
    c = _ouro(_primeiro(_gerador().t6))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T6,),
        "CC:art4",
    )
    assert c.quoted_text is None


def test_rn803_t7_inciso_como_paragrafo_romano() -> None:
    disps = [_d("CC:art2", 1), _d("CC:art2.inc3", 2)]
    c = _ouro(_primeiro(_gerador(disps).t7))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.CORRIGIDA,
        (ErrorType.T7,),
        "CC:art2.inc3",
    )
    assert c.span.startswith("§ III do art. 2º")


def test_rn803_t7_paragrafo_como_inciso_arabico() -> None:
    disps = [_d("CC:art3", 1), _d("CC:art3.par2", 2)]
    c = _ouro(_primeiro(_gerador(disps).t7))
    assert c.correct_provision == "CC:art3.par2"
    assert c.span.startswith("inciso 2 do art. 3º")


def test_rn503_t7_descarta_inciso_i_quando_ha_paragrafo_unico() -> None:
    disps = [_d("CC:art2", 1), _d("CC:art2.inc1", 2), _d("CC:art2.parunico", 3)]
    _nunca(_gerador(disps).t7)


def test_rn803_t7_descarta_quando_leitura_errada_existe() -> None:
    disps = [_d("CC:art2", 1), _d("CC:art2.inc3", 2), _d("CC:art2.par3", 3)]
    _nunca(_gerador(disps).t7)


def test_rn803_t9_sem_diploma_no_paragrafo() -> None:
    caso = _primeiro(_gerador().t9)
    c = _ouro(caso)
    assert (c.state, c.errors) == (CitationState.DIVERGENTE, (ErrorType.T9,))
    assert c.correct_provision == caso.origin
    restante = caso.text.replace(c.span, " ")
    assert not has_citation_cue(restante)


def test_rn402_5a_correta_com_trecho_de_descendente() -> None:
    g = _gerador()
    caso = _primeiro(lambda r: g.correct(r, 2))
    c = _ouro(caso)
    assert c.state is CitationState.CONFERIDA and not c.errors
    assert c.correct_provision in g.index.ancestors(caso.origin or "")


def _base_armadilhas() -> Generator:
    disps = [
        _d("CC:art1", 1, _texto("rep")),
        _d("CC:art2", 2, _texto("rep")),
        _d("CC:art3", 3, _texto("blo")),
        _d("CC:art4", 4),
        _d("CF:art1", 1),
    ]
    indice = GeneratorIndex.build(disps, ["CC", "CF"], block_texts=[_texto("blo")])
    return Generator(indice, ConsultaLexmlFalsa(False))


def test_rn402_5a_trecho_repetido_no_citado_e_conferida() -> None:
    caso = _primeiro(_base_armadilhas().correct_repeated_quote)
    c = _ouro(caso)
    assert (c.state, c.errors) == (CitationState.CONFERIDA, ())
    assert c.cited_provision in ("CC:art1", "CC:art2") and c.correct_provision == c.cited_provision


def test_rn406_trecho_em_dois_dispositivos_nao_corrige() -> None:
    g = _base_armadilhas()
    vistos = set()
    for i in range(300):
        caso = g.trap_ambiguous(random.Random(i))
        if caso is None:
            continue
        c = _ouro(caso)
        assert c.state is CitationState.DIVERGENTE
        assert c.cited_provision not in ("CC:art1", "CC:art2")
        if c.cited_provision in g.index.provisions:
            assert (c.errors, c.correct_provision) == ((ErrorType.T5,), c.cited_provision)
        else:
            assert (c.errors, c.correct_provision) == ((ErrorType.T2,), NONEXISTENT)
        vistos.add(c.errors)
    assert vistos == {(ErrorType.T2,), (ErrorType.T5,)}


def test_rn402_bloqueio_trecho_em_bloco_de_alteracao_fica_divergente() -> None:
    g = _base_armadilhas()
    caso = _primeiro(g.trap_block)
    c = _ouro(caso)
    assert (c.state, c.correct_provision) == (CitationState.DIVERGENTE, "CC:art3")
    assert c.errors in ((ErrorType.T3,), (ErrorType.T4,))


def test_rn404_trecho_curto_nao_busca_outro_dispositivo() -> None:
    g = _base_armadilhas()
    c = _ouro(_primeiro(g.trap_short))
    assert (c.state, c.errors, c.correct_provision) == (
        CitationState.DIVERGENTE,
        (ErrorType.T2,),
        NONEXISTENT,
    )
    assert len((c.quoted_text or "").split()) == g.min_quoted_text_words - 1
    assert c.cited_provision not in g.index.provisions


def test_rn402_armadilha_sem_trechos_disponiveis_nao_gera() -> None:
    g = _gerador()
    _nunca(g.trap_ambiguous)
    _nunca(g.trap_block)
    _nunca(g.correct_repeated_quote)


def test_rn802_gerar_produz_corretas_iguais_a_erradas() -> None:
    disps = [_d(f"CC:art{n}", n) for n in range(1, 30)]
    disps += [_d(f"CC:art{n}.inc1", 100 + n) for n in range(1, 30)]
    disps += [_d("CC:art40", 200, "(Revogado)", R), _d("CF:art1", 1), _d("CF:art2", 2)]
    disps += [_d("CC:art41", 201, _texto("q"), amended_by="Lei nº 12.345 de 01/02/2010")]
    disps += [_d("CC:art42", 202, _texto("rep")), _d("CF:art3", 3, _texto("rep"))]
    disps += [_d("CC:art43", 203, _texto("blo"))]
    indice = GeneratorIndex.build(disps, ["CC", "CF"], block_texts=[_texto("blo")])

    class Alternada:
        def query_law(self, numero: int, ano: int) -> LexmlAnswer:
            existe = numero == 12345 and ano == 2010
            return LexmlAnswer(law_urn(numero, ano), existe, "t", date(2026, 12, 1))

    casos = Generator(indice, Alternada()).generate(4)
    corretas = [c for c in casos if c.correct]
    assert len(corretas) == len(casos) - len(corretas)
    assert {c.transformation for c in casos} == set(Transformation)
