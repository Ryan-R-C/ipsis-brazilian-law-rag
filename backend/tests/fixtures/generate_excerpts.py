"""Generates the source excerpts used as fixtures (RN-806: law text only by script).

Reads the cached raw source (`dados/cache/<ID>.json`, written by the ingestion) and writes to
`tests/fixtures/recorte_<ID>.json` a tree with only the chosen articles, keeping their
structural ancestors and the top-level metadata. Usage:

    uv run python tests/fixtures/generate_excerpts.py
"""

import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
CACHE = ROOT / "dados" / "cache"
OUTPUT = Path(__file__).resolve().parent

# CC articles chosen because they cover the ingestion cases (source identifiers).
CC_ARTICLES = {
    "art1",  # original, never amended
    "art3",  # given wording (caput) and repealed clauses
    "art44",  # renumbering (sole paragraph -> § 1º), addition, indirect amendment
    "art48-1",  # added article (48-A)
    "art50",  # applicability suppression on the article; nodes of a converted MP
    "art62",  # vetoed clause
    "art186",  # version by court decision (ignored, RN-106)
    "art206-1",  # added article with text restored by law
    "art227",  # repealed caput with sole paragraph in force
    "art423",  # original text restored after an MP
    "art1142",  # restoration after an MP whose version has the same text as the previous law
    "art981",  # amendment veto (the provision stays in force)
    "art1768",  # article repealed in the source, but caput added again (status conflict)
}

# CPC, CF and LGPD articles with the stage 2 cases (RN v1.3).
CPC_ARTICLES = {
    "art1",  # original, never amended
    "art833",  # applicability suppression (the clause stays in force)
    "art1042",  # suppression by law, outside an MP, marked "(Revogada)"
}
CF_ARTICLES = {
    "art7",  # amendment rectification (clause XXIX)
    "art40",  # suppression by constitutional amendment, outside an MP
    "art42",  # suppression followed by re-addition, without a label in the version in force
    "art134",  # move by constitutional amendment (old node and new node)
    "art135",  # move by constitutional amendment (old node and new node)
}
LGPD_ARTICLES = {
    "art52",  # overridden veto
    "art55-3",  # MP repeated by the conversion law (55-C, V-B) and suppressed MP
}
EXCERPTS = {"CC": CC_ARTICLES, "CPC": CPC_ARTICLES, "CF": CF_ARTICLES, "LGPD": LGPD_ARTICLES}

TOP_KEYS = (
    "@id",
    "@type",
    "legislationIdentifier",
    "legislationDate",
    "legislationType",
    "legislationLegalForce",
    "headline",
    "name",
    "alternateName",
    "abstract",
    "sameAs",
)


def _as_list(x: Any) -> list[Any]:
    return x if isinstance(x, list) else ([] if x is None else [x])


def _tail(node: dict[str, Any]) -> str:
    return str(node.get("legislationIdentifier", "")).split("!")[-1]


def _prune(node: dict[str, Any], articles: set[str]) -> dict[str, Any] | None:
    """Keeps the node if it is one of the chosen articles or an ancestor of one."""
    if _tail(node).split(",")[0] in articles:
        return node
    children = [f for f in (_prune(c, articles) for c in _as_list(node.get("hasPart"))) if f]
    if not children:
        return None
    copy_ = {k: v for k, v in node.items() if k != "hasPart"}
    copy_["hasPart"] = children
    return copy_


def generate(statute_id: str, articles: set[str]) -> Path:
    raw = json.loads((CACHE / f"{statute_id}.json").read_text(encoding="utf-8"))
    excerpt = {k: raw[k] for k in TOP_KEYS if k in raw}
    excerpt["hasPart"] = _prune(raw["hasPart"], articles)
    target_path = OUTPUT / f"recorte_{statute_id}.json"
    target_path.write_text(
        json.dumps(excerpt, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return target_path


if __name__ == "__main__":
    missing = [d for d in EXCERPTS if not (CACHE / f"{d}.json").exists()]
    if missing:
        sys.exit(
            f"cache missing for {missing}: run the ingestion first "
            "(uv run python -m ipsis.ingestion --todos)"
        )
    for statute_id, articles in EXCERPTS.items():
        print(generate(statute_id, articles))
