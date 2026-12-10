"""RN-404 (quando o texto citado bate) e similaridade do T5 (RN-402, passo 5c).

Texto sintético, sem texto de lei (RN-806).
"""

from ipsis.validator.comparison import (
    count_words,
    normalize_official,
    normalize_quoted,
    similarity,
)

OFICIAL = "O gato azul pula o muro alto; corre pelo quintal e dorme na varanda da casa velha."


def test_rn404_normaliza_caixa_espacos_aspas_travessoes_e_pontuacao_final() -> None:
    assert normalize_quoted("  “O  Gato — azul”. ") == "o gato - azul"
    assert normalize_quoted("«corre pelo quintal»;") == "corre pelo quintal"
    assert normalize_official("O gato – azul.") == "o gato - azul"


def test_rn404_unicode_nfc() -> None:
    decomposto = "varanda da casa vélha"
    assert normalize_quoted(decomposto) == normalize_quoted("varanda da casa vélha")


def test_rn404_retira_anotacoes() -> None:
    assert normalize_official("dorme na varanda (Redação dada pela Lei nº 1, de 2000)") == (
        "dorme na varanda"
    )
    assert normalize_quoted("dorme na varanda (Incluído pela Lei nº 2)") == "dorme na varanda"


def test_rn404_retira_rotulos_do_texto_citado() -> None:
    assert normalize_quoted("Art. 5º O gato azul") == "o gato azul"
    assert normalize_quoted("Art. 1.015-A. O gato") == "o gato"
    assert normalize_quoted("§ 2º O gato azul") == "o gato azul"
    assert normalize_quoted("Parágrafo único. O gato") == "o gato"
    assert (
        normalize_quoted("o muro alto; II – corre pelo quintal")
        == "o muro alto; corre pelo quintal"
    )
    assert normalize_quoted("o muro alto; b) corre") == "o muro alto; corre"
    # Romano só em maiúsculas: "di –" não é rótulo.
    assert normalize_quoted("o muro; di – corre") == "o muro; di - corre"


def test_rn404_contagem_de_palavras() -> None:
    assert count_words(normalize_quoted("o gato azul pula o muro")) == 6


def test_rn402_5c_similaridade_alta_para_alteracao_leve() -> None:
    # uma palavra interna removida
    s = similarity("gato azul pula o muro alto; corre quintal e dorme", OFICIAL)
    assert s.ratio >= 0.9
    assert OFICIAL[s.start : s.end] == "gato azul pula o muro alto; corre pelo quintal e dorme"
    # duas palavras vizinhas trocadas
    s = similarity("gato azul o pula muro alto; corre pelo quintal e dorme", OFICIAL)
    assert s.ratio >= 0.85


def test_rn402_5c_similaridade_baixa_para_alteracao_pesada() -> None:
    s = similarity("gato verde nada o rio fundo; voa sobre telhado e dorme", OFICIAL)
    assert s.ratio < 0.6


def test_rn402_5c_palavras_inventadas_baixam_a_similaridade() -> None:
    s = similarity("zebra listrada pula o muro trovao distante", OFICIAL)
    assert s.ratio < 0.6


def test_rn402_5c_similaridade_identica_e_vazia() -> None:
    assert similarity("o muro alto", OFICIAL).ratio == 1.0
    assert similarity("", OFICIAL).ratio == 0.0
    assert similarity("xyz", "").ratio == 0.0
