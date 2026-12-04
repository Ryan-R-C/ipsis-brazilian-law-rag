"""RN-201 a RN-208: extração de citações por regra (e pelo LLM, com extrator falso).

Os textos usam só a forma das citações (tabela da RN-202) e frases neutras; nenhum texto de lei.
"""

from collections.abc import Sequence
from datetime import date

import pytest

from ipsis.citations.extracao import CitacaoLLM, extrair, extrair_por_regra
from ipsis.citations.normalizacao import normalizar
from ipsis.domain import Citacao, MetodoExtracao, TipoCitacao

HOJE = date(2026, 12, 1)


def ids(texto: str, **kw: int) -> list[str | None]:
    return [normalizar(c, hoje=HOJE).dispositivo_id for c in extrair_por_regra(texto, **kw)]


def unica(texto: str) -> Citacao:
    (c,) = extrair_por_regra(texto)
    return c


# RN-202: uma linha da tabela, ao menos um caso.


@pytest.mark.parametrize(
    ("texto", "trecho", "esperado"),
    [
        ("Aplica-se o art. 186 do CC ao caso.", "art. 186 do CC", "CC:art186"),
        ("Vale o artigo 186 do Código Civil.", "artigo 186 do Código Civil", "CC:art186"),
        ("Vale o art. 186 do código civil.", "art. 186 do código civil", "CC:art186"),
    ],
)
def test_rn202_artigo_mais_diploma(texto: str, trecho: str, esperado: str) -> None:
    c = unica(texto)
    assert (c.trecho, c.tipo, c.metodo_extracao) == (
        trecho,
        TipoCitacao.ESPECIFICA,
        MetodoExtracao.REGRA,
    )
    assert texto[c.inicio : c.fim] == trecho
    assert ids(texto) == [esperado]


def test_rn202_diploma_mais_artigo() -> None:
    c = unica("Segundo a CF/88, art. 5º, o tema é outro.")
    assert (c.trecho, c.diploma_escrito, c.dispositivo_escrito) == (
        "CF/88, art. 5º",
        "CF/88",
        "art. 5º",
    )
    assert ids("Nos termos do NCPC, art. 972, § 4º, há regra.") == ["CPC:art972.par4"]


def test_rn202_inciso_romano_sem_palavra() -> None:
    assert ids("Veja o art. 5º, LXXVIII, da CF.") == ["CF:art5.inc78"]
    assert ids("Veja o art. 5º, I, a, da CF.") == ["CF:art5.inc1.alia"]


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("Veja o inciso II do art. 1º do CC.", "CC:art1.inc2"),
        ("Veja o § 1º do art. 5º da CF.", "CF:art5.par1"),
        ("Veja a alínea a do inciso I do art. 3º do CC.", "CC:art3.inc1.alia"),
        ("Veja o inciso II do § 1º do art. 5º da CF.", "CF:art5.par1.inc2"),
        ("Veja o item 2 da alínea b do inciso I do art. 3º do CC.", "CC:art3.inc1.alib.item2"),
    ],
)
def test_rn202_nivel_inferior_antes_do_artigo(texto: str, esperado: str) -> None:
    assert ids(texto) == [esperado]


@pytest.mark.parametrize(
    "texto",
    ["Veja o parágrafo único do art. 927 do CC.", "Veja o art. 927, parágrafo único, do CC."],
)
def test_rn202_paragrafo_unico(texto: str) -> None:
    assert ids(texto) == ["CC:art927.parunico"]


@pytest.mark.parametrize(
    "texto", ["Veja o caput do art. 5º da CF.", "Veja o art. 5º, caput, da CF."]
)
def test_rn202_caput(texto: str) -> None:
    assert ids(texto) == ["CF:art5.cpt"]


def test_rn202_numero_com_ponto_de_milhar() -> None:
    assert ids("Cabe o art. 1.015 do CPC.") == ["CPC:art1015"]


def test_rn202_artigo_acrescido() -> None:
    assert ids("Veja o art. 1.071-A do CC.") == ["CC:art1071A"]
    assert ids("Veja o art. 5º-A da CF.") == ["CF:art5A"]
    assert ids("Veja o § 1º-A do art. 7º da CF.") == ["CF:art7.par1A"]


def test_rn202_rn203_lista_vira_uma_citacao_por_dispositivo() -> None:
    texto = "Veja os arts. 186 e 187 do CC."
    cs = extrair_por_regra(texto)
    assert [c.trecho for c in cs] == ["arts. 186 e 187 do CC"] * 2
    assert ids(texto) == ["CC:art186", "CC:art187"]
    assert ids("Veja os arts. 186, 187 e 188 do CC.") == ["CC:art186", "CC:art187", "CC:art188"]
    assert ids("Veja o art. 5º, incisos I e II, da CF.") == ["CF:art5.inc1", "CF:art5.inc2"]
    assert ids("Veja os §§ 1º e 2º do art. 5º da CF.") == ["CF:art5.par1", "CF:art5.par2"]
    assert ids("Veja o art. 186 e o art. 187 do CC.") == [None, "CC:art187"]
    assert ids("Veja o art. 186 e art. 187 do CC.") == ["CC:art186", "CC:art187"]


def test_rn202_rn203_intervalo() -> None:
    assert ids("Veja os arts. 186 a 188 do CC.") == ["CC:art186", "CC:art187", "CC:art188"]
    assert ids("Veja o art. 5º, incisos I a III, da CF.") == [
        "CF:art5.inc1",
        "CF:art5.inc2",
        "CF:art5.inc3",
    ]


def test_rn203_intervalo_acima_do_maximo_so_pontas() -> None:
    assert ids("Veja os arts. 1º a 30 do CC.", max_intervalo=20) == ["CC:art1", "CC:art30"]
    assert len(ids("Veja os arts. 1º a 20 do CC.", max_intervalo=20)) == 20
    assert ids("Veja os arts. 1.071-A a 1.071-C do CC.") == ["CC:art1071A", "CC:art1071C"]


@pytest.mark.parametrize(
    ("texto", "diploma"),
    [
        ("A Lei 8.078/90 trata do tema.", "Lei 8.078/90"),
        (
            "A Lei nº 8.078, de 11 de setembro de 1990, trata.",
            "Lei nº 8.078, de 11 de setembro de 1990",
        ),
        ("O DL 5.452/43 trata do tema.", "DL 5.452/43"),
    ],
)
def test_rn202_lei_por_numero(texto: str, diploma: str) -> None:
    c = unica(texto)
    assert (c.tipo, c.diploma_escrito, c.dispositivo_escrito) == (
        TipoCitacao.GENERICA,
        diploma,
        None,
    )


def test_rn202_artigo_de_lei_por_numero() -> None:
    assert ids("Veja o art. 6º da Lei nº 8.078, de 11 de setembro de 1990.") == ["CDC:art6"]
    assert ids("Veja o art. 2º do DL 5.452/43.") == ["CLT:art2"]
    assert ids("Veja a Lei 13.709/2018, art. 7º.") == ["LGPD:art7"]


# RN-204: herança de diploma.


def test_rn204_herda_o_ultimo_diploma_do_paragrafo() -> None:
    assert ids("O CC trata do tema. O art. 186 é claro.") == [None, "CC:art186"]
    assert ids("O art. 5º da CF vale. O art. 186 do CC também. E o art. 187.") == [
        "CF:art5",
        "CC:art186",
        "CC:art187",
    ]


def test_rn204_sem_diploma_no_paragrafo_fica_sem_diploma() -> None:
    c = unica("A questão está no art. 1.832.")
    assert c.diploma_escrito is None
    n = normalizar(c, hoje=HOJE)
    assert (n.diploma_id, n.caminho) == (None, "art1832")


def test_rn204_paragrafo_termina_na_quebra_de_linha() -> None:
    assert ids("O art. 186 do CC vale.\nO art. 187 também.") == ["CC:art186", None]


def test_rn204_constituicao_minuscula_solta_nao_conta() -> None:
    assert ids("A constituição da sociedade segue o art. 997.") == [None]
    assert ids("Veja o art. 5º da constituição.") == ["CF:art5"]
    assert ids("A Constituição protege. O art. 5º é claro.") == [None, "CF:art5"]


def test_rn204_diploma_fora_do_dicionario_tambem_e_herdado() -> None:
    cs = extrair_por_regra("Veja o art. 5º do Decreto nº 9.580/2018. O art. 6º também.")
    ns = [normalizar(c, hoje=HOJE) for c in cs]
    assert [n.apelido_desconhecido for n in ns] == [True, True]
    assert [n.caminho for n in ns] == ["art5", "art6"]


def test_rn204_anafora_herda() -> None:
    texto = "O art. 186 do CC vale, e o art. 187 do mesmo Código também."
    assert ids(texto) == ["CC:art186", "CC:art187"]
    assert ids("Veja o art. 5º desta Lei.") == [None]


# RN-206: texto citado.


def test_rn206_aspas_depois_e_antes() -> None:
    c = unica("Conforme o art. 186 do CC, “frase qualquer entre aspas”.")
    assert c.texto_citado == "frase qualquer entre aspas"
    c = unica("“frase qualquer entre aspas” (art. 186 do CC).")
    assert c.texto_citado == "frase qualquer entre aspas"
    c = unica('Segundo o art. 186 do CC: "frase com aspas retas".')
    assert c.texto_citado == "frase com aspas retas"


def test_rn206_aspas_em_outra_frase_nao_contam() -> None:
    c = unica("O art. 186 do CC vale. Ele diz “frase qualquer”.")
    assert c.texto_citado is None


def test_rn206_aspas_entre_duas_citacoes_ficam_sem_dono() -> None:
    cs = extrair_por_regra("O art. 186 do CC diz “frase qualquer” e o art. 187 do CC também.")
    assert [c.texto_citado for c in cs] == [None, None]


def test_rn206_lista_nao_recebe_texto_citado() -> None:
    cs = extrair_por_regra("Os arts. 186 e 187 do CC dizem “frase qualquer”.")
    assert [c.texto_citado for c in cs] == [None, None]


def test_rn206_citacao_dentro_das_aspas_nao_e_extraida() -> None:
    c = unica("Conforme o art. 186 do CC, “frase que remete ao art. 5º da CF”.")
    assert c.trecho == "art. 186 do CC"


# RN-207: referência genérica.


def test_rn207_referencia_generica() -> None:
    c = unica("Conforme o Código Civil, o tema é privado.")
    assert (c.tipo, c.diploma_escrito, c.dispositivo_escrito) == (
        TipoCitacao.GENERICA,
        "Código Civil",
        None,
    )
    assert extrair_por_regra("conforme o código civil, nada.") == []


# RN-201 e RN-208: LLM só no que as regras não reconheceram; falha não bloqueia.


class ExtratorFalso:
    def __init__(self, resposta: object = None, erro: bool = False) -> None:
        self.trechos: list[str] = []
        self.resposta = resposta
        self.erro = erro

    def extrair(self, trecho: str) -> Sequence[CitacaoLLM]:
        self.trechos.append(trecho)
        if self.erro:
            raise RuntimeError("falha do provedor")
        return self.resposta  # type: ignore[return-value]


def test_rn201_llm_so_recebe_frase_com_indicio_nao_reconhecido() -> None:
    llm = ExtratorFalso(resposta=[])
    texto = "Aplica-se o art. 186 do CC. Veja a lei de licitações. Nada mais."
    r = extrair(texto, extrator_llm=llm)
    assert llm.trechos == ["Veja a lei de licitações."]
    assert [c.trecho for c in r.citacoes] == ["art. 186 do CC"]


def test_rn201_citacao_do_llm_registra_metodo() -> None:
    llm = ExtratorFalso(
        resposta=[CitacaoLLM("artigo quinto da CF", "CF", "art. 5º", None)],
    )
    r = extrair("O artigo quinto da CF diz isso.", extrator_llm=llm)
    (c,) = r.citacoes
    assert (c.trecho, c.metodo_extracao, c.inicio) == ("artigo quinto da CF", MetodoExtracao.LLM, 2)
    assert normalizar(c, hoje=HOJE).dispositivo_id == "CF:art5"


@pytest.mark.parametrize(
    "llm",
    [
        ExtratorFalso(erro=True),
        ExtratorFalso(resposta="não é lista"),
        ExtratorFalso(resposta=[CitacaoLLM("trecho ausente", "CF", "art. 5º", None)]),
        ExtratorFalso(resposta=[CitacaoLLM("artigo quinto da CF", "CF", "quinto", None)]),
    ],
)
def test_rn208_falha_do_llm_nao_bloqueia_as_regras(llm: ExtratorFalso) -> None:
    texto = "O art. 186 do CC vale. O artigo quinto da CF diz isso."
    r = extrair(texto, extrator_llm=llm)
    # A genérica "CF" é achada por regra; o "artigo quinto" ficaria para o LLM.
    assert [c.trecho for c in r.citacoes] == ["art. 186 do CC", "CF"]
    assert r.falhas_llm == 1


def test_rn208_sem_extrator_llm_so_regras() -> None:
    r = extrair("O artigo quinto da CF diz isso.")
    assert [c.tipo for c in r.citacoes] == [TipoCitacao.GENERICA]
    assert (r.falhas_llm, r.trechos_sem_llm) == (0, 1)


# Achados da revisão (revisor-rn): cada um levaria a citação ao diploma ou ao texto errado.


def test_rn110_confira_minusculo_nao_e_a_sigla_cf() -> None:
    assert ids("Ver art. 186, cf. art. 187 do CC.") == [None, "CC:art187"]


@pytest.mark.parametrize(
    "texto",
    [
        "Veja o art. 5º do Código Civil antigo.",
        "Veja o art. 7º do CPC antigo.",
        "Veja o art. 1.228 do Código Civil francês.",
        "Veja o art. 6º do Código Penal militar.",
        "Veja o art. 5º da constituição estadual.",
        "Veja o art. 5º da Constituição paulista.",
        "Segundo o CC, o art. 5º da lei municipal nº 1.234/2010 vale.",
        "Segundo o CC, o art. 5º da Lei estadual 1.234/2010 vale.",
        "Segundo a CF, o art. 7º da Convenção Americana vale.",
        "Segundo a CF, o art. 10 do Ato das Disposições Constitucionais Transitórias vale.",
    ],
)
def test_rn301_qualificador_ou_nome_fora_do_dicionario_nao_resolve(texto: str) -> None:
    especificas = [c for c in extrair_por_regra(texto) if c.tipo is TipoCitacao.ESPECIFICA]
    (c,) = especificas
    n = normalizar(c, hoje=HOJE)
    assert (n.diploma_id, n.apelido_desconhecido) == (None, True), c.diploma_escrito


def test_rn206_aspas_de_outra_frase_nao_contam() -> None:
    texto = 'Veja-se: "um texto qualquer de cinco palavras." O art. 187 do CC trata de outra coisa.'
    assert unica(texto).texto_citado is None


def test_rn204_diploma_antes_e_lista_depois() -> None:
    assert ids("Veja CF, art. 5º, e art. 186 do CC.") == ["CF:art5", "CC:art186"]


def test_rn203_lista_com_artigo_no_singular_e_diploma() -> None:
    assert ids("Segundo a CF, o art. 186 e 187 do CC.") == [None, "CC:art186", "CC:art187"]
    assert ids("Veja o art. 186 a 188 do CC.") == ["CC:art186", "CC:art187", "CC:art188"]
    assert ids("O art. 5º da CF e 6 meses depois.") == ["CF:art5"]


def test_rn301_nome_de_norma_nao_atravessa_a_frase() -> None:
    cs = extrair_por_regra("O art. 1º da Lei 8.078. O CC, art. 186, diz.")
    assert [c.diploma_escrito for c in cs] == ["Lei 8.078", "CC"]
    assert [normalizar(c, hoje=HOJE).dispositivo_id for c in cs] == ["CDC:art1", "CC:art186"]


def test_rn302_sufixo_so_colado_ao_hifen() -> None:
    c = extrair_por_regra("O art. 5º - a CF garante.")[0]
    assert normalizar(c, hoje=HOJE).caminho == "art5"


@pytest.mark.parametrize(
    ("texto", "escrito"),
    [
        ("O art. 359-M-A do CP diz.", "art. 359-M-A"),
        ("O CP, art. 359-M-A, diz.", "art. 359-M-A"),
        ("O art. 359-M-A, § 1º, do CP diz.", "art. 359-M-A, § 1º"),
        ("O inciso II-A-B do art. 5º da CF diz.", "inciso II-A-B do art. 5º"),
        ("O CP, art. 359-M–A, diz.", "art. 359-M–A"),
        ("O CP, art. 359–M–A, diz.", "art. 359–M–A"),
        ("O CP, art. 359-M -A, diz.", "art. 359-M -A"),
        ("O CP, art. 359-M - A, diz.", "art. 359-M - A"),
        ("O CP, art. 359-M-AB, diz.", "art. 359-M-AB"),
        ("O CP, art. 359-M-1, diz.", "art. 359-M-1"),
        ("Os arts. 5º, § 2º e 359-M–A do CP dizem.", None),
    ],
)
def test_rn302_sufixo_encadeado_nao_e_cortado(texto: str, escrito: str | None) -> None:
    """RN-302 v1.6: "-M-A" não tem ID na RN-303; a citação fica inteira e sem ID canônico."""
    *_, c = extrair_por_regra(texto)
    assert escrito is None or c.dispositivo_escrito == escrito
    n = normalizar(c, hoje=HOJE)
    assert n.sufixo_encadeado and n.caminho is None and n.dispositivo_id is None
    assert n.diploma_id in {"CP", "CF"}


def test_rn302_travessao_e_espaco_no_sufixo_simples() -> None:
    assert ids("O CP, art. 359–M, diz.") == ["CP:art359M"]
    assert ids("O CP, art. 359-M - a lei diz.") == ["CP:art359M"]  # minúscula solta não é sufixo


def test_rn302_sufixo_encadeado_em_lista_marca_so_o_item() -> None:
    cs = extrair_por_regra("Os arts. 359-M-A e 359-L do CP dizem.")
    ns = [normalizar(c, hoje=HOJE) for c in cs]
    assert [n.sufixo_encadeado for n in ns] == [True, False]
    assert ns[1].dispositivo_id == "CP:art359L"


def test_rn206_texto_citado_do_llm_tem_de_estar_entre_aspas_na_frase() -> None:
    texto = "O artigo quinto da CF diz “frase entre aspas”."
    ok = ExtratorFalso(
        resposta=[CitacaoLLM("artigo quinto da CF", "CF", "art. 5º", "frase entre aspas")]
    )
    (c,) = extrair(texto, extrator_llm=ok).citacoes
    assert c.texto_citado == "frase entre aspas"
    for ruim in (
        CitacaoLLM("artigo quinto da CF", "CF", "art. 5º", "frase completada pelo modelo"),
        CitacaoLLM("artigo quinto da CF", "CC", "art. 5º", None),
    ):
        r = extrair(texto, extrator_llm=ExtratorFalso(resposta=[ruim]))
        assert r.falhas_llm == 1


def test_rn701_falha_do_llm_nao_vai_para_o_log_com_texto(caplog: pytest.LogCaptureFixture) -> None:
    texto = "O artigo quinto da CF diz isso."

    class Vazador:
        def extrair(self, trecho: str) -> Sequence[CitacaoLLM]:
            raise RuntimeError(trecho)

    extrair(texto, extrator_llm=Vazador())
    assert caplog.records and all("quinto" not in r.getMessage() for r in caplog.records)


def test_rn203_artigos_no_plural_com_desdobramento_e_numero_solto() -> None:
    """Lista mista: "arts." no plural com um só artigo lido, depois um desdobramento e números
    soltos antes do diploma. Os números soltos são mais artigos da lista (decisão da etapa 6)."""
    texto = "Ver arts. 5º, § 2º e 6º da CF."
    cs = extrair_por_regra(texto)
    assert [c.trecho for c in cs] == ["arts. 5º, § 2º e 6º da CF"] * 2
    assert [c.tipo for c in cs] == [TipoCitacao.ESPECIFICA] * 2
    assert ids(texto) == ["CF:art5.par2", "CF:art6"]
    assert ids("Ver arts. 5º, LXXVIII, 6º e 7º da CF.") == ["CF:art5.inc78", "CF:art6", "CF:art7"]
    assert ids("Ver arts. 5º, § LXXVIII e 6º da CF.") == ["CF:art5.par78", "CF:art6"]


def test_rn203_numero_solto_sem_diploma_logo_depois_nao_vira_artigo() -> None:
    # O segundo item é a CF solta (referência genérica).
    assert ids("Ver arts. 5º, § 2º, e 6 meses depois a CF.") == [None, None]
    # No singular, "§ 2º e 6º" pode ser lista de parágrafos: não vira artigo.
    assert ids("Ver art. 5º, § 2º e 6º da CF.") == [None, None]


def test_rn206_extracao_guarda_posicao_do_texto_citado() -> None:
    """A correção do T5 troca só o que está entre as aspas (RN-505)."""
    for texto in (
        "Conforme o art. 186 do CC, “frase qualquer entre aspas”.",
        "“frase qualquer” (art. 186 do CC).",
    ):
        c = unica(texto)
        assert c.inicio_texto_citado is not None and c.fim_texto_citado is not None
        assert texto[c.inicio_texto_citado : c.fim_texto_citado] == c.texto_citado
    c = unica("O art. 186 do CC vale.")
    assert (c.inicio_texto_citado, c.fim_texto_citado) == (None, None)


def test_rn206_llm_texto_citado_com_posicao() -> None:
    texto = "O artigo quinto da CF diz “frase qualquer”."
    llm = ExtratorFalso(
        resposta=[CitacaoLLM("artigo quinto da CF", "CF", "art. 5º", "frase qualquer")]
    )
    (c,) = [
        c
        for c in extrair(texto, extrator_llm=llm).citacoes
        if c.metodo_extracao is MetodoExtracao.LLM
    ]
    assert c.inicio_texto_citado is not None and c.fim_texto_citado is not None
    assert texto[c.inicio_texto_citado : c.fim_texto_citado] == "frase qualquer"


def test_rn206_lista_mista_com_diploma_antes_nao_recebe_texto_citado() -> None:
    """Achado da revisão da etapa 6: o item solto virava citação simples e levava as aspas."""
    cs = extrair_por_regra(
        "Na forma do CC, arts. 5º, parágrafo único e 6º do CC, “frase qualquer”."
    )
    especificas = [c for c in cs if c.tipo is TipoCitacao.ESPECIFICA]
    assert len(especificas) == 2
    assert [c.texto_citado for c in especificas] == [None, None]
    assert len({(c.inicio, c.fim) for c in especificas}) == 1


def test_rn203_numero_solto_com_milhar_ou_sufixo_e_ano_nao() -> None:
    assert ids("Ver arts. 1.009, § 1º e 1.015 do CPC.") == ["CPC:art1009.par1", "CPC:art1015"]
    assert ids("Ver arts. 5º, § 2º e 6º-A da CF.") == ["CF:art5.par2", "CF:art6A"]
    # Número de quatro dígitos sem ponto é ano, não artigo.
    assert "CF:art1988" not in ids("Ver arts. 5º, § 2º, 1988 da CF.")


# --- RN-208: o dispositivo lido pelo LLM tem de estar no trecho (decisão do usuário, etapa 7) ---


@pytest.mark.parametrize(
    ("frase", "trecho", "dispositivo"),
    [
        ("Conforme o terceiro artigo do CC, vale.", "terceiro artigo do CC", "art. 3"),
        ("Pelo artigo mil e quinze do CPC, vale.", "artigo mil e quinze do CPC", "art. 1015"),
        (
            "Pelo inciso segundo do artigo mil e quinze do CPC, vale.",
            "inciso segundo do artigo mil e quinze do CPC",
            "art. 1015, inciso II",
        ),
        (
            "Veja o inciso III do artigo quinto da CF.",
            "inciso III do artigo quinto da CF",
            "art. 5, inciso III",
        ),
        (
            "Veja o parágrafo único do artigo vigésimo primeiro do CC.",
            "parágrafo único do artigo vigésimo primeiro do CC",
            "art. 21, parágrafo único",
        ),
        (
            "Veja a alínea b do inciso I do artigo sétimo da LGPD.",
            "alínea b do inciso I do artigo sétimo da LGPD",
            "art. 7, inciso I, alínea b",
        ),
    ],
)
def test_rn208_dispositivo_do_llm_com_os_numeros_do_trecho_e_aceito(
    frase: str, trecho: str, dispositivo: str
) -> None:
    llm = ExtratorFalso(resposta=[CitacaoLLM(trecho, None, dispositivo, None)])
    r = extrair(frase, extrator_llm=llm)
    assert r.falhas_llm == 0
    assert [
        c.dispositivo_escrito for c in r.citacoes if c.metodo_extracao is MetodoExtracao.LLM
    ] == [dispositivo]


@pytest.mark.parametrize(
    ("trecho", "dispositivo"),
    [
        ("terceiro artigo do CC", "art. 1"),  # número trocado pelo LLM
        ("terceiro artigo do CC", "art. 3, inciso II"),  # inciso que não está no trecho
        ("terceiro artigo do CC", "art. 3, parágrafo único"),
        ("terceiro artigo do CC", "art. 3-A"),  # sufixo que não está no trecho
        ("inciso segundo do terceiro artigo do CC", "art. 3, inciso II, alínea c"),
    ],
)
def test_rn208_dispositivo_do_llm_fora_do_trecho_ignora_a_frase(
    trecho: str, dispositivo: str
) -> None:
    frase = f"Antes. Conforme o {trecho}, vale. Depois."
    r = extrair(
        frase, extrator_llm=ExtratorFalso(resposta=[CitacaoLLM(trecho, "CC", dispositivo, None)])
    )
    assert r.falhas_llm == 1
    assert all(c.metodo_extracao is MetodoExtracao.REGRA for c in r.citacoes)
