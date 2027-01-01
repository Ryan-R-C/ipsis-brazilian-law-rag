"""Portfolio README (stage 9): the numbers come from the evaluation's `resumo.json` (RN-804) and
the README has no law text (RN-806)."""

import json
import re
from pathlib import Path

from evaluation.readme import README, SUMMARY, numbers_block, update
from ipsis.config import Config

ROOT = Path(__file__).resolve().parents[2]


def _summary() -> dict:
    return json.loads(SUMMARY.read_text(encoding="utf-8"))


def test_rn804_numbers_block_comes_from_the_summary() -> None:
    r = _summary()
    r["citacoes_ouro"], r["estado_certo"] = 500, 497
    r["correcoes"]["total"], r["correcoes"]["corretas"] = 80, 79
    r["correcoes_indevidas"]["contagem"] = 0
    pt = numbers_block(r, "pt")
    assert "497/500" in pt and "| 79/80 |" in pt and "**0**" in pt
    en = numbers_block(r, "en")
    assert "497/500" in en and "Wrongful corrections" in en


def test_rn804_update_replaces_only_the_block() -> None:
    r = _summary()
    old = "antes\n<!-- numeros:pt:inicio -->\nvelho\n<!-- numeros:pt:fim -->\ndepois\n"
    new = update(old, r)
    assert new.startswith("antes\n") and new.endswith("depois\n")
    assert "velho" not in new and numbers_block(r, "pt") in new
    assert update(new, r) == new


def test_rn804_readme_numbers_match_summary() -> None:
    """If this fails, run `uv run python -m evaluation.readme` after `evaluation.run`."""
    text = README.read_text(encoding="utf-8")
    for language in ("pt", "en"):
        assert f"<!-- numeros:{language}:inicio -->" in text, language
    assert update(text, _summary()) == text


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def test_rn806_readme_without_law_text() -> None:
    """No sequence of MIN_PALAVRAS_TEXTO_CITADO + 1 words from the README is in the base."""
    n = Config().min_quoted_text_words + 1
    grams: set[tuple[str, ...]] = set()
    for file_path in (ROOT / "dados" / "base").glob("*.jsonl"):
        if file_path.name.endswith(".blocos.jsonl"):
            continue
        for row in file_path.read_text(encoding="utf-8").splitlines():
            ws = _words(json.loads(row).get("texto") or "")
            grams.update(tuple(ws[i : i + n]) for i in range(len(ws) - n + 1))
    ws = _words(README.read_text(encoding="utf-8"))
    copied = [ws[i : i + n] for i in range(len(ws) - n + 1) if tuple(ws[i : i + n]) in grams]
    assert not copied, copied


# --- Surviving mutants of RN-8xx ---

# Made-up numbers, all different, so that a row reading the wrong key shows.
MADE_UP = {
    "citacoes_ouro": 900,
    "estado_certo": 801,
    "recall_extracao": 0.925,
    "acuracia_estado": 0.89,
    "correcoes": {"total": 74, "esperadas": 86, "corretas": 63},
    "correcoes_indevidas": {"contagem": 11, "taxa": 0.1486},
    "corrigida_onde_ouro_e_divergente": 7,
}
VALUES = ["900", "801/900", "92.5%", "63/74", "**11**", "7"]


def _values(block: str) -> list[str]:
    return [row.split("|")[2].strip() for row in block.splitlines()[2:]]


def test_rn804_each_row_of_the_table_shows_its_own_metric() -> None:
    """RN-804: the run records, among others, "recall da extração", the corrections and the
    "contagem absoluta de correções indevidas"; each row of the README table shows its own."""
    for language in ("pt", "en"):
        assert _values(numbers_block(MADE_UP, language)) == VALUES, language


def test_rn804_update_rewrites_the_block_of_both_languages() -> None:
    """The README is bilingual: a block left behind would publish old RN-804 numbers."""
    old = "".join(
        f"<!-- numeros:{language}:inicio -->\nzorbo\n<!-- numeros:{language}:fim -->\n"
        for language in ("pt", "en")
    )
    new = update(old, MADE_UP)
    assert "zorbo" not in new
    for language in ("pt", "en"):
        assert numbers_block(MADE_UP, language) in new, language
