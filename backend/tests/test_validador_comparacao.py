"""RN-404 (quando o texto citado bate) e similaridade do T5 (RN-402, passo 5c).

Texto sintético, sem texto de lei (RN-806).
"""

from ipsis.validador.comparacao import (
    contar_palavras,
    normalizar_citado,
    normalizar_oficial,
    similaridade,
)

OFICIAL = "O gato azul pula o muro alto; corre pelo quintal e dorme na varanda da casa velha."


def test_rn404_normaliza_caixa_espacos_aspas_travessoes_e_pontuacao_final() -> None:
    assert normalizar_citado("  “O  Gato — azul”. ") == "o gato - azul"
    assert normalizar_citado("«corre pelo quintal»;") == "corre pelo quintal"
    assert normalizar_oficial("O gato – azul.") == "o gato - azul"


def test_rn404_unicode_nfc() -> None:
    decomposto = "varanda da casa vélha"
    assert normalizar_citado(decomposto) == normalizar_citado("varanda da casa vélha")


def test_rn404_retira_anotacoes() -> None:
    assert normalizar_oficial("dorme na varanda (Redação dada pela Lei nº 1, de 2000)") == (
        "dorme na varanda"
    )
    assert normalizar_citado("dorme na varanda (Incluído pela Lei nº 2)") == "dorme na varanda"


def test_rn404_retira_rotulos_do_texto_citado() -> None:
    assert normalizar_citado("Art. 5º O gato azul") == "o gato azul"
    assert normalizar_citado("Art. 1.015-A. O gato") == "o gato"
    assert normalizar_citado("§ 2º O gato azul") == "o gato azul"
    assert normalizar_citado("Parágrafo único. O gato") == "o gato"
    assert (
        normalizar_citado("o muro alto; II – corre pelo quintal")
        == "o muro alto; corre pelo quintal"
    )
    assert normalizar_citado("o muro alto; b) corre") == "o muro alto; corre"
    # Romano só em maiúsculas: "di –" não é rótulo.
    assert normalizar_citado("o muro; di – corre") == "o muro; di - corre"


def test_rn404_contagem_de_palavras() -> None:
    assert contar_palavras(normalizar_citado("o gato azul pula o muro")) == 6


def test_rn402_5c_similaridade_alta_para_alteracao_leve() -> None:
    # uma palavra interna removida
    s = similaridade("gato azul pula o muro alto; corre quintal e dorme", OFICIAL)
    assert s.razao >= 0.9
    assert OFICIAL[s.inicio : s.fim] == "gato azul pula o muro alto; corre pelo quintal e dorme"
    # duas palavras vizinhas trocadas
    s = similaridade("gato azul o pula muro alto; corre pelo quintal e dorme", OFICIAL)
    assert s.razao >= 0.85


def test_rn402_5c_similaridade_baixa_para_alteracao_pesada() -> None:
    s = similaridade("gato verde nada o rio fundo; voa sobre telhado e dorme", OFICIAL)
    assert s.razao < 0.6


def test_rn402_5c_palavras_inventadas_baixam_a_similaridade() -> None:
    s = similaridade("zebra listrada pula o muro trovao distante", OFICIAL)
    assert s.razao < 0.6


def test_rn402_5c_similaridade_identica_e_vazia() -> None:
    assert similaridade("o muro alto", OFICIAL).razao == 1.0
    assert similaridade("", OFICIAL).razao == 0.0
    assert similaridade("xyz", "").razao == 0.0
