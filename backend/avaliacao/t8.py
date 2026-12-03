"""Experimento T8 (RN-408): mede o juiz nas linhas rotuladas à mão (RN-802).

Lê `avaliacao/dados/t8_rotulos.jsonl`: as linhas da amostra das linhas de base
(`relatorios/t8_amostra-<data>.jsonl`) com o campo `rotulo` preenchido por uma pessoa
(SUSTENTA ou NAO_SUSTENTA). Linhas sem rótulo ficam de fora. A classe positiva é NAO_SUSTENTA,
que é o erro que o T8 quer achar; INCERTO e falhas do juiz são contados à parte.

Chama o provedor e exige `IPSIS_T8_EXPERIMENTAL=1`; não roda no CI.

    IPSIS_T8_EXPERIMENTAL=1 uv run python -m avaliacao.t8
"""

import argparse
import json
import os
import sys
import time
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from avaliacao.linhas_de_base import percentil
from ipsis.config import Config
from ipsis.validador.t8 import JuizT8

DIR_AVALIACAO = Path(__file__).resolve().parent
ROTULOS = DIR_AVALIACAO / "dados" / "t8_rotulos.jsonl"
DIR_RELATORIOS = DIR_AVALIACAO / "relatorios"
ROTULOS_VALIDOS = ("SUSTENTA", "NAO_SUSTENTA")


def ler_linhas(caminho: Path) -> list[dict[str, Any]]:
    with caminho.open(encoding="utf-8") as f:
        return [json.loads(linha) for linha in f if linha.strip()]


def avaliar_t8(
    linhas: Iterable[Mapping[str, Any]],
    juiz: JuizT8,
    config: Config,
    *,
    texto_oficial: Callable[[str], str] | None = None,
    relogio: Callable[[], float] = time.perf_counter,
) -> dict[str, Any]:
    """RN-408: só com `T8_EXPERIMENTAL` ativo. INCERTO ou falha sobre uma linha NAO_SUSTENTA
    conta como falso negativo (o erro passou); sobre SUSTENTA, não conta como falso positivo.
    `texto_oficial` relê o dispositivo da base (RN-806); sem ele, usa o da linha."""
    if not config.t8_experimental:
        raise RuntimeError("o juiz T8 só roda com IPSIS_T8_EXPERIMENTAL ativo (RN-408)")
    k = dict.fromkeys(("rotuladas", "vp", "fp", "fn", "vn", "incertos", "falhas"), 0)
    latencias: list[float] = []
    for linha in linhas:
        rotulo = linha.get("rotulo")
        if rotulo not in ROTULOS_VALIDOS:
            continue
        k["rotuladas"] += 1
        real = rotulo == "NAO_SUSTENTA"
        oficial = (
            texto_oficial(linha["dispositivo_id"]) if texto_oficial else linha["texto_oficial"]
        )
        inicio = relogio()
        try:
            veredito = juiz.julgar(linha["afirmacao"], linha["dispositivo_id"], oficial)["veredito"]
        except Exception:
            veredito = None
            k["falhas"] += 1
        latencias.append((relogio() - inicio) * 1000)
        if veredito == "INCERTO":
            k["incertos"] += 1
        if veredito not in ("SUSTENTA", "NAO_SUSTENTA"):
            k["fn"] += real
            continue
        previsto = veredito == "NAO_SUSTENTA"
        chave = {(True, True): "vp", (True, False): "fp", (False, True): "fn"}.get(
            (previsto, real), "vn"
        )
        k[chave] += 1
    vp, fp, fn = k["vp"], k["fp"], k["fn"]
    decididas = k["rotuladas"] - k["incertos"] - k["falhas"]
    return {
        **k,
        "precisao": vp / (vp + fp) if vp + fp else None,
        "recall": vp / (vp + fn) if vp + fn else None,
        "cobertura": decididas / k["rotuladas"] if k["rotuladas"] else None,
        "latencia_p50_ms": percentil(latencias, 0.5),
        "latencia_p95_ms": percentil(latencias, 0.95),
    }


def relatorio_md(r: Mapping[str, Any], data: str) -> str:
    def pct(x: float | None) -> str:
        return "—" if x is None else f"{100 * x:.1f}%"

    def num(x: float | None, formato: str) -> str:
        return "—" if x is None else format(x, formato)

    return "\n".join(
        [
            f"# Experimento T8 (RN-408) — {data}",
            "",
            "Classe positiva: NAO_SUSTENTA (afirmação que o dispositivo não sustenta).",
            "",
            "| Medida | Valor |",
            "| --- | --- |",
            f"| Linhas rotuladas | {r['rotuladas']} |",
            f"| VP / FP / FN / VN | {r['vp']} / {r['fp']} / {r['fn']} / {r['vn']} |",
            f"| Precisão | {pct(r['precisao'])} |",
            f"| Recall | {pct(r['recall'])} |",
            f"| Cobertura (com veredito) | {pct(r['cobertura'])} |",
            f"| INCERTO | {r['incertos']} |",
            f"| Falhas do juiz | {r['falhas']} |",
            f"| Latência p50 / p95 | {num(r['latencia_p50_ms'], '.0f')} ms / "
            f"{num(r['latencia_p95_ms'], '.0f')} ms |",
            f"| Custo total | US$ {num(r.get('custo_usd'), '.4f')} |",
            "",
            "INCERTO ou falha sobre uma afirmação NAO_SUSTENTA conta como falso negativo.",
            "",
            "O veredito nunca muda o estado da citação nem aparece na interface (RN-408).",
            "",
        ]
    )


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - usa o provedor
    from avaliacao.linhas_de_base import MedidorDeRodada
    from ipsis.api.ambiente import carregar_ambiente, precos_por_modelo
    from ipsis.base.repositorio import SqliteRepositorio
    from ipsis.config import carregar_config
    from ipsis.ingestao.coleta import hoje_no_brasil
    from ipsis.llm import ClienteAnthropic
    from ipsis.llm.juiz import JuizPorLLM
    from ipsis.validador.indice import IndiceBase

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--rotulos", type=Path, default=ROTULOS)
    p.add_argument("--saida", type=Path, default=DIR_RELATORIOS)
    a = p.parse_args(argv)
    config = carregar_config()
    if not config.t8_experimental:
        print("defina IPSIS_T8_EXPERIMENTAL=1 (RN-408)")
        return 2
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("defina ANTHROPIC_API_KEY: o juiz chama o provedor")
        return 2
    if not a.rotulos.exists():
        print(f"{a.rotulos} não existe: rotule a amostra das linhas de base primeiro (RN-802)")
        return 2
    ambiente = carregar_ambiente()
    precos = precos_por_modelo(ambiente)
    if ambiente.llm_modelo not in precos:
        print("defina IPSIS_LLM_PRECO_ENTRADA_USD_MTOK e IPSIS_LLM_PRECO_SAIDA_USD_MTOK (RN-706)")
        return 2
    medidor = MedidorDeRodada(precos)
    juiz = JuizPorLLM(
        ClienteAnthropic(
            modelo=ambiente.llm_modelo, esforco=ambiente.llm_esforco, medidor=medidor.registrar
        )
    )
    indice = IndiceBase(SqliteRepositorio.construir(ambiente.dir_base))
    r = avaliar_t8(ler_linhas(a.rotulos), juiz, config, texto_oficial=indice.texto_integral)
    r["custo_usd"] = medidor.total_usd
    data = hoje_no_brasil().isoformat()
    a.saida.mkdir(parents=True, exist_ok=True)
    (a.saida / f"t8-{data}.md").write_text(relatorio_md(r, data), encoding="utf-8")
    print(
        f"rotuladas: {r['rotuladas']} · precisão: {r['precisao']} · recall: {r['recall']} · "
        f"custo: US$ {medidor.total_usd:.4f}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
