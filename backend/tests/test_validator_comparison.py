"""RN-404 (when the quoted text matches) and T5 similarity (RN-402, step 5c).

Synthetic text, no law text (RN-806).
"""

from ipsis.validator.comparison import (
    count_words,
    normalize_official,
    normalize_quoted,
    similarity,
)

OFFICIAL = "O gato azul pula o muro alto; corre pelo quintal e dorme na varanda da casa velha."


def test_rn404_normalizes_case_spaces_quotes_dashes_and_final_punctuation() -> None:
    assert normalize_quoted("  “O  Gato — azul”. ") == "o gato - azul"
    assert normalize_quoted("«corre pelo quintal»;") == "corre pelo quintal"
    assert normalize_official("O gato – azul.") == "o gato - azul"


def test_rn404_unicode_nfc() -> None:
    decomposed = "varanda da casa vélha"
    assert normalize_quoted(decomposed) == normalize_quoted("varanda da casa vélha")


def test_rn404_strips_annotations() -> None:
    assert normalize_official("dorme na varanda (Redação dada pela Lei nº 1, de 2000)") == (
        "dorme na varanda"
    )
    assert normalize_quoted("dorme na varanda (Incluído pela Lei nº 2)") == "dorme na varanda"


def test_rn404_strips_labels_from_the_quoted_text() -> None:
    assert normalize_quoted("Art. 5º O gato azul") == "o gato azul"
    assert normalize_quoted("Art. 1.015-A. O gato") == "o gato"
    assert normalize_quoted("§ 2º O gato azul") == "o gato azul"
    assert normalize_quoted("Parágrafo único. O gato") == "o gato"
    assert (
        normalize_quoted("o muro alto; II – corre pelo quintal")
        == "o muro alto; corre pelo quintal"
    )
    assert normalize_quoted("o muro alto; b) corre") == "o muro alto; corre"
    # Roman numerals only in upper case: "di –" is not a label.
    assert normalize_quoted("o muro; di – corre") == "o muro; di - corre"


def test_rn404_word_count() -> None:
    assert count_words(normalize_quoted("o gato azul pula o muro")) == 6


def test_rn402_5c_high_similarity_for_light_change() -> None:
    # one inner word removed
    s = similarity("gato azul pula o muro alto; corre quintal e dorme", OFFICIAL)
    assert s.ratio >= 0.9
    assert OFFICIAL[s.start : s.end] == "gato azul pula o muro alto; corre pelo quintal e dorme"
    # two neighbor words swapped
    s = similarity("gato azul o pula muro alto; corre pelo quintal e dorme", OFFICIAL)
    assert s.ratio >= 0.85


def test_rn402_5c_low_similarity_for_heavy_change() -> None:
    s = similarity("gato verde nada o rio fundo; voa sobre telhado e dorme", OFFICIAL)
    assert s.ratio < 0.6


def test_rn402_5c_invented_words_lower_the_similarity() -> None:
    s = similarity("zebra listrada pula o muro trovao distante", OFFICIAL)
    assert s.ratio < 0.6


def test_rn402_5c_identical_and_empty_similarity() -> None:
    assert similarity("o muro alto", OFFICIAL).ratio == 1.0
    assert similarity("", OFFICIAL).ratio == 0.0
    assert similarity("xyz", "").ratio == 0.0
