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
