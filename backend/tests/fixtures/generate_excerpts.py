"""Gera os recortes da fonte usados como fixture (RN-806: texto legal só por script).

Lê o bruto em cache (`dados/cache/<ID>.json`, gravado pela ingestão) e grava em
`tests/fixtures/recorte_<ID>.json` uma árvore com só os artigos escolhidos, preservando os
ancestrais estruturais e os metadados do topo. Uso:

    uv run python tests/fixtures/generate_excerpts.py
"""

import json
import sys
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[3]
CACHE = RAIZ / "dados" / "cache"
SAIDA = Path(__file__).resolve().parent

# Artigos do CC escolhidos por cobrirem os casos da ingestão (identificadores da fonte).
ARTIGOS_CC = {
    "art1",  # original, sem alteração
    "art3",  # redação dada (caput) e incisos revogados
    "art44",  # renumeração (parágrafo único -> § 1º), inclusão, alteração indireta
    "art48-1",  # artigo acrescido (48-A)
    "art50",  # supressão de aplicabilidade no artigo; nós de MP convertida
    "art62",  # inciso vetado
    "art186",  # versão por decisão judicial (ignorada, RN-106)
    "art206-1",  # artigo acrescido com restauração de texto por lei
    "art227",  # caput revogado com parágrafo único vigente
    "art423",  # restauração do texto original após MP
    "art1142",  # restauração após MP cuja versão tem o mesmo texto da lei anterior
    "art981",  # veto de alteração (dispositivo continua vigente)
    "art1768",  # artigo revogado na fonte, mas caput reincluído (conflito de status)
}

# Artigos do CPC, da CF e da LGPD com os casos da etapa 2 (RN v1.3).
ARTIGOS_CPC = {
    "art1",  # original, sem alteração
    "art833",  # supressão de aplicabilidade (inciso continua vigente)
    "art1042",  # supressão por lei, fora de MP, com marca "(Revogada)"
}
ARTIGOS_CF = {
    "art7",  # retificação de emenda (inciso XXIX)
    "art40",  # supressão por emenda, fora de MP
    "art42",  # supressão seguida de reinclusão, sem rótulo na versão vigente
    "art134",  # deslocamento por emenda (nó antigo e nó novo)
    "art135",  # deslocamento por emenda (nó antigo e nó novo)
}
ARTIGOS_LGPD = {
    "art52",  # veto rejeitado
    "art55-3",  # MP repetida pela lei de conversão (55-C, V-B) e MP suprimida
}
RECORTES = {"CC": ARTIGOS_CC, "CPC": ARTIGOS_CPC, "CF": ARTIGOS_CF, "LGPD": ARTIGOS_LGPD}

CHAVES_TOPO = (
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


def _lista(x: Any) -> list[Any]:
    return x if isinstance(x, list) else ([] if x is None else [x])


def _cauda(no: dict[str, Any]) -> str:
    return str(no.get("legislationIdentifier", "")).split("!")[-1]


def _podar(no: dict[str, Any], artigos: set[str]) -> dict[str, Any] | None:
    """Mantém o nó se ele é um dos artigos escolhidos ou ancestral de um deles."""
    if _cauda(no).split(",")[0] in artigos:
        return no
    filhos = [f for f in (_podar(c, artigos) for c in _lista(no.get("hasPart"))) if f]
    if not filhos:
        return None
    copia = {k: v for k, v in no.items() if k != "hasPart"}
    copia["hasPart"] = filhos
    return copia


def gerar(diploma_id: str, artigos: set[str]) -> Path:
    bruto = json.loads((CACHE / f"{diploma_id}.json").read_text(encoding="utf-8"))
    recorte = {k: bruto[k] for k in CHAVES_TOPO if k in bruto}
    recorte["hasPart"] = _podar(bruto["hasPart"], artigos)
    destino = SAIDA / f"recorte_{diploma_id}.json"
    destino.write_text(
        json.dumps(recorte, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8"
    )
    return destino


if __name__ == "__main__":
    ausentes = [d for d in RECORTES if not (CACHE / f"{d}.json").exists()]
    if ausentes:
        sys.exit(
            f"cache ausente para {ausentes}: rode antes a ingestão "
            "(uv run python -m ipsis.ingestion --todos)"
        )
    for diploma_id, artigos in RECORTES.items():
        print(gerar(diploma_id, artigos))
