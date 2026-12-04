"""Rodada de avaliação (RN-804, RN-805, RN-808).

Lê o conjunto de teste, extrai (só regras), normaliza e valida cada caso, e grava:
- `avaliacao/relatorios/<data>.md`: relatório legível;
- `avaliacao/relatorios/resumo.json`: métricas determinísticas (sem latência), comparadas no CI.

Com `--comparar-com <resumo.json>`, termina com código 1 se a contagem de correções indevidas
subir em relação à referência (RN-808).

    uv run python -m avaliacao.rodar
    uv run python -m avaliacao.rodar --comparar-com /tmp/resumo_main.json --sem-gravar
"""

import argparse
import json
import statistics
import sys
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from avaliacao.modelo import Caso, CitacaoOuro, ler_casos
from ipsis.assembly import build_index, build_validator
from ipsis.base.lexml import ConsultaGuardada, ConsultaNormasLexml, ResolverLexml
from ipsis.clock import today_in_brazil
from ipsis.config import Config, carregar_config
from ipsis.domain import EstadoCitacao, ResultadoValidacao, TipoErro
from ipsis.validator.indice import IndiceBase
from ipsis.validator.validador import Validador

RAIZ = Path(__file__).resolve().parents[2]
DIR_BASE = RAIZ / "dados" / "base"
DIR_AVALIACAO = Path(__file__).resolve().parent
CASOS = DIR_AVALIACAO / "dados" / "injetados.jsonl"
CONSULTAS = DIR_AVALIACAO / "dados" / "consultas_lexml.json"
DIR_RELATORIOS = DIR_AVALIACAO / "relatorios"
TIPOS = (
    TipoErro.T1,
    TipoErro.T2,
    TipoErro.T3,
    TipoErro.T4,
    TipoErro.T5,
    TipoErro.T6,
    TipoErro.T7,
    TipoErro.T9,
)
CORRIGIDA = EstadoCitacao.CORRIGIDA


@dataclass(slots=True)
class Contagens:
    """Acumuladores da rodada."""

    citacoes_ouro: int = 0
    extraidas_do_ouro: int = 0
    extras: int = 0  # citações extraídas que não estão no ouro
    extras_corrigidas: int = 0
    estado_certo: int = 0
    confusao: Counter[tuple[str, str]] = field(default_factory=Counter)
    por_tipo: dict[str, Counter[str]] = field(default_factory=dict)  # vp, fp, fn
    corrigidas: int = 0
    corrigidas_esperadas: int = 0
    corretas: int = 0  # CORRIGIDA para o alvo do ouro, onde o ouro é CORRIGIDA
    indevidas_em_correta: int = 0
    indevidas_alvo_errado: int = 0
    corrigida_onde_ouro_divergente: int = 0
    por_transformacao: dict[str, Counter[bool]] = field(default_factory=dict)
    falhas: list[str] = field(default_factory=list)
    latencias_ms: list[float] = field(default_factory=list)


def _alvo(r: ResultadoValidacao) -> str | None:
    return r.correcao.dispositivo_id if r.correcao else r.dispositivo_id


def _comparar(ouro: CitacaoOuro, r: ResultadoValidacao | None, k: Contagens) -> bool:
    previstos = set(r.erros) if r else set()
    for t in TIPOS:
        c = k.por_tipo.setdefault(t.value, Counter())
        esperado = t in ouro.erros
        if esperado and t in previstos:
            c["vp"] += 1
        elif esperado:
            c["fn"] += 1
        elif t in previstos:
            c["fp"] += 1
    estado = r.estado.value if r else "NAO_EXTRAIDA"
    k.confusao[(ouro.estado.value, estado)] += 1
    if ouro.estado is CORRIGIDA:
        k.corrigidas_esperadas += 1
    certo = r is not None and r.estado is ouro.estado and set(r.erros) == set(ouro.erros)
    if r is not None and r.estado is CORRIGIDA:
        k.corrigidas += 1
        alvo = _alvo(r)
        if not ouro.erros:
            k.indevidas_em_correta += 1
        elif alvo != ouro.dispositivo_correto:
            k.indevidas_alvo_errado += 1
        elif ouro.estado is CORRIGIDA:
            k.corretas += 1
        if ouro.estado is EstadoCitacao.DIVERGENTE:
            k.corrigida_onde_ouro_divergente += 1
        certo = certo and alvo == ouro.dispositivo_correto
    return certo


def avaliar(casos: list[Caso], validador: Validador) -> Contagens:
    """RN-804: compara o resultado de cada citação com o rótulo-ouro."""
    k = Contagens()
    for caso in casos:
        inicio = time.perf_counter()
        resultados = validador.validar_texto(caso.texto)
        k.latencias_ms.append((time.perf_counter() - inicio) * 1000)
        por_posicao = {(r.citacao.inicio, r.citacao.fim): r for r in resultados}
        posicoes_ouro = {(o.inicio, o.fim) for o in caso.citacoes}
        for extraida in resultados:
            if (extraida.citacao.inicio, extraida.citacao.fim) not in posicoes_ouro:
                k.extras += 1
                k.extras_corrigidas += extraida.estado is CORRIGIDA
        caso_certo = True
        for ouro in caso.citacoes:
            k.citacoes_ouro += 1
            r = por_posicao.get((ouro.inicio, ouro.fim))
            k.extraidas_do_ouro += r is not None
            certo = _comparar(ouro, r, k)
            k.estado_certo += certo
            caso_certo = caso_certo and certo
        chave = caso.transformacao.value if caso.transformacao else caso.fonte.value
        k.por_transformacao.setdefault(chave, Counter())[caso_certo] += 1
        if not caso_certo:
            k.falhas.append(caso.id)
    return k


def _razao(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def resumo(k: Contagens, config: Config) -> dict[str, Any]:
    """Métricas determinísticas da rodada (RN-804), sem latência."""
    indevidas = k.indevidas_em_correta + k.indevidas_alvo_errado + k.extras_corrigidas
    deteccao = {
        t: {
            "precisao": _razao(c["vp"], c["vp"] + c["fp"]),
            "recall": _razao(c["vp"], c["vp"] + c["fn"]),
            "vp": c["vp"],
            "fp": c["fp"],
            "fn": c["fn"],
        }
        for t, c in sorted(k.por_tipo.items())
    }
    return {
        "citacoes_ouro": k.citacoes_ouro,
        "recall_extracao": _razao(k.extraidas_do_ouro, k.citacoes_ouro),
        "citacoes_extras": k.extras,
        "estado_certo": k.estado_certo,
        "acuracia_estado": _razao(k.estado_certo, k.citacoes_ouro),
        "deteccao": deteccao,
        "correcoes": {
            "total": k.corrigidas,
            "esperadas": k.corrigidas_esperadas,
            "corretas": k.corretas,
            "taxa_acerto": _razao(k.corretas, k.corrigidas_esperadas),
            "precisao": _razao(k.corretas, k.corrigidas),
        },
        "correcoes_indevidas": {
            "contagem": indevidas,
            "taxa": _razao(indevidas, k.corrigidas) if k.corrigidas else 0.0,
            "em_citacao_correta": k.indevidas_em_correta,
            "alvo_diferente_do_ouro": k.indevidas_alvo_errado,
            "em_citacao_fora_do_ouro": k.extras_corrigidas,
            "limite_rn805": config.limite_correcao_indevida,
        },
        "corrigida_onde_ouro_e_divergente": k.corrigida_onde_ouro_divergente,
        # RN-808: o portão do CI soma as indevidas da RN-804 e as CORRIGIDA onde o ouro é
        # DIVERGENTE, que a fórmula da RN-804 não vê quando o alvo coincide com o ouro.
        "portao_rn808": indevidas + k.corrigida_onde_ouro_divergente,
        "por_transformacao": {
            t: {"casos": c[True] + c[False], "certos": c[True]}
            for t, c in sorted(k.por_transformacao.items())
        },
        "custo_por_resposta_usd": 0.0,
        "casos_errados": k.falhas,
    }


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def relatorio_md(r: dict[str, Any], k: Contagens, data: str, casos: Path) -> str:
    lat = sorted(k.latencias_ms)
    p50 = statistics.median(lat) if lat else 0.0
    p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else 0.0
    ind = r["correcoes_indevidas"]
    cor = r["correcoes"]
    linhas = [
        f"# Avaliação — {data}",
        "",
        f"Conjunto: `{casos.relative_to(RAIZ) if casos.is_relative_to(RAIZ) else casos}`, "
        f"{r['citacoes_ouro']} citações. Extração só por regras; sem LLM.",
        "",
        "## Resumo (RN-804)",
        "",
        "| Métrica | Valor |",
        "| --- | --- |",
        f"| Recall da extração | {_pct(r['recall_extracao'])} |",
        f"| Estado e erros iguais ao ouro | {_pct(r['acuracia_estado'])} "
        f"({r['estado_certo']}/{r['citacoes_ouro']}) |",
        f"| Correções feitas | {cor['total']} |",
        f"| Taxa de acerto das correções | {_pct(cor['taxa_acerto'])} "
        f"({cor['corretas']}/{cor['esperadas']}) |",
        f"| **Correções indevidas** | **{ind['contagem']}** (taxa {_pct(ind['taxa'])}; "
        f"limite RN-805: {_pct(ind['limite_rn805'])}) |",
        f"| CORRIGIDA onde o ouro é DIVERGENTE | {r['corrigida_onde_ouro_e_divergente']} |",
        f"| Citações extraídas fora do ouro | {r['citacoes_extras']} |",
        f"| Latência por caso (p50 / p95) | {p50:.1f} ms / {p95:.1f} ms |",
        "| Custo por resposta | US$ 0,00 (sem LLM) |",
        "",
        "## Detecção por tipo de erro",
        "",
        "| Tipo | Precisão | Recall | VP | FP | FN |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for t, d in r["deteccao"].items():
        linhas.append(
            f"| {t} | {_pct(d['precisao'])} | {_pct(d['recall'])} "
            f"| {d['vp']} | {d['fp']} | {d['fn']} |"
        )
    linhas += ["", "## Por transformação", "", "| Transformação | Certos |", "| --- | --- |"]
    for t, d in r["por_transformacao"].items():
        linhas.append(f"| {t} | {d['certos']}/{d['casos']} |")
    linhas += ["", "## Estado esperado × obtido", "", "| Ouro | Obtido | Citações |"]
    linhas.append("| --- | --- | --- |")
    for (o, p), n in sorted(k.confusao.items()):
        linhas.append(f"| {o} | {p} | {n} |")
    if r["casos_errados"]:
        linhas += ["", "## Casos com resultado diferente do ouro", ""]
        linhas += [f"- `{c}`" for c in r["casos_errados"]]
    linhas += [
        "",
        "Correção indevida (RN-804) = CORRIGIDA em citação correta + CORRIGIDA para alvo "
        "diferente do ouro; aqui também conta CORRIGIDA em citação extraída fora do ouro.",
        "",
        "O conjunto atual tem só erros injetados (RN-803), gerados da mesma base e com as mesmas "
        "formas de escrita que a extração reconhece. O número mede a coerência com as RN, não o "
        "desempenho em respostas reais de LLMs, que dependem de rotulagem humana (RN-802).",
        "",
    ]
    return "\n".join(linhas)


def montar_validador(
    *, rede: bool = False, config: Config | None = None, indice: IndiceBase | None = None
) -> Validador:
    """The validator over the versioned base, with the stored LexML answers (RN-806). `indice`
    reuses an index already built from `dados/base/` (the tests share one)."""
    guardada = ConsultaGuardada(CONSULTAS, ResolverLexml() if rede else None)
    return build_validator(indice or build_index(DIR_BASE), ConsultaNormasLexml(guardada), config)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--casos", type=Path, default=CASOS)
    p.add_argument("--saida", type=Path, default=DIR_RELATORIOS)
    p.add_argument("--comparar-com", type=Path, help="resumo.json de referência (RN-808)")
    p.add_argument("--sem-gravar", action="store_true", help="não grava relatório nem resumo")
    p.add_argument("--rede", action="store_true", help="consulta o LexML para o que faltar")
    a = p.parse_args(argv)

    config = carregar_config()
    validador = montar_validador(rede=a.rede, config=config)
    casos = ler_casos(a.casos)
    k = avaliar(casos, validador)
    r = resumo(k, config)
    data = today_in_brazil().isoformat()
    if not a.sem_gravar:
        a.saida.mkdir(parents=True, exist_ok=True)
        (a.saida / f"{data}.md").write_text(relatorio_md(r, k, data, a.casos), encoding="utf-8")
        (a.saida / "resumo.json").write_text(
            json.dumps(r, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
    ind = r["correcoes_indevidas"]["contagem"]
    portao = r["portao_rn808"]
    print(
        f"citações: {r['citacoes_ouro']} · recall da extração: {_pct(r['recall_extracao'])} · "
        f"estado certo: {_pct(r['acuracia_estado'])} · correções: {r['correcoes']['total']} · "
        f"indevidas: {ind} · CORRIGIDA onde o ouro é DIVERGENTE: "
        f"{r['corrigida_onde_ouro_e_divergente']}"
    )
    if a.comparar_com is not None:
        if not a.comparar_com.exists():
            print(f"referência {a.comparar_com} não existe; nada a comparar")
            return 0
        ref = json.loads(a.comparar_com.read_text(encoding="utf-8"))
        anterior = (
            ref["portao_rn808"] if "portao_rn808" in ref else ref["correcoes_indevidas"]["contagem"]
        )
        if portao > anterior:
            print(f"FALHA (RN-808): correções indevidas subiram de {anterior} para {portao}")
            return 1
        print(f"correções indevidas (portão RN-808): {portao} (referência: {anterior})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
