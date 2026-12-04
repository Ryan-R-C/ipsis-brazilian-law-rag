"""Linhas de base (RN-807): LLM sozinho, RAG sem validador e RAG com validador.

As três versões respondem às mesmas perguntas (`avaliacao/dados/perguntas.jsonl`). O texto que
cada versão exibiria é medido pelo validador, só com regras: quantas citações não conferem e
quantas delas chegariam ao usuário sem aviso. Também mede latência e custo por resposta
(RN-804). Grava `avaliacao/relatorios/linhas_de_base-<data>.md`, `linhas_de_base.json` e a
amostra do T8 para rotular à mão (`t8_amostra-<data>.jsonl`, RN-408 e RN-802).

Chama o provedor de verdade e custa dinheiro: não roda no CI. Precisa da chave do provedor
(`ANTHROPIC_API_KEY`, `OPENAI_API_KEY` ou `MOONSHOT_API_KEY`, conforme `IPSIS_LLM_PROVEDOR`) e,
para medir o custo, dos preços `IPSIS_LLM_PRECO_*_USD_MTOK` (variáveis em `.env.example`).

    uv run python -m avaliacao.linhas_de_base --limite 5 --teto-usd 2
"""

import argparse
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from ipsis.dominio import EstadoCitacao, ResultadoValidacao
from ipsis.llm import Mensagem, Precos, Uso
from ipsis.rag.assistente import Assistente, Final
from ipsis.validador.indice import IndiceBase
from ipsis.validador.validador import frase_da_afirmacao

DIR_AVALIACAO = Path(__file__).resolve().parent
PERGUNTAS = DIR_AVALIACAO / "dados" / "perguntas.jsonl"
DIR_RELATORIOS = DIR_AVALIACAO / "relatorios"

E = EstadoCitacao
PROBLEMAS = (E.DIVERGENTE, E.CORRIGIDA)  # no texto exibido, CORRIGIDA = citação errada

SISTEMA_SOZINHO = """\
Você é um assistente de pesquisa sobre legislação federal brasileira. Responda à pergunta \
citando os dispositivos que a fundamentam.

Regras:
- Cite cada dispositivo na forma "art. N do SIGLA", "§ 1º do art. N do SIGLA" ou "inciso II do \
art. N do SIGLA", com as siglas CF, CC, CPC, CP, CPP, CLT, CDC, CTN, ECA e LGPD.
- Ao transcrever texto de lei, ponha-o entre aspas.
- Responda em português, em texto corrido, sem títulos nem marcação."""


class Versao(StrEnum):
    LLM_SOZINHO = "LLM sozinho"
    RAG_SEM_VALIDADOR = "RAG sem validador"
    RAG_COM_VALIDADOR = "RAG com validador"


@dataclass(frozen=True, slots=True)
class Pergunta:
    id: str
    diploma: str  # diploma em que a resposta deve estar (estratificação)
    pergunta: str


def ler_perguntas(caminho: Path) -> list[Pergunta]:
    with caminho.open(encoding="utf-8") as f:
        return [Pergunta(**json.loads(linha)) for linha in f if linha.strip()]


class MedidorDeRodada:
    """Soma o custo das chamadas (o `Medidor` do `ClienteAnthropic`). Um modelo sem preço deixa
    o custo desconhecido em vez de contar zero."""

    def __init__(self, precos: Mapping[str, Precos]) -> None:
        self.precos = dict(precos)
        self.total_usd = 0.0
        self.sem_preco = False  # na resposta atual (a rodada zera a cada resposta)
        self.gasto_desconhecido = False  # em algum momento da rodada

    def registrar(self, modelo: str, uso: Uso) -> None:
        p = self.precos.get(modelo)
        if p is None:
            self.sem_preco = self.gasto_desconhecido = True
        else:
            self.total_usd += p.custo(uso)


@dataclass(slots=True)
class Medida:
    versao: Versao
    pergunta_id: str
    texto_exibido: str = ""
    resultados: tuple[ResultadoValidacao, ...] = ()
    estados: Counter[str] = field(default_factory=Counter)
    problemas: int = 0
    sem_aviso: int = 0
    latencia_ms: float = 0.0
    custo_usd: float | None = None
    falha: str | None = None


@dataclass(slots=True)
class Rodada:
    """As três versões usam o mesmo modelo, a mesma recuperação e o mesmo validador."""

    assistente: Assistente
    medidor: MedidorDeRodada
    relogio: Callable[[], float] = time.perf_counter

    def _responder(self, versao: Versao, pergunta: str) -> tuple[str, Counter[str]]:
        """O texto exibido e os trechos que a versão marca ao usuário como DIVERGENTE."""
        if versao is Versao.LLM_SOZINHO:
            mensagens: list[Mensagem] = [("user", pergunta)]
            return "".join(self.assistente.modelo.gerar(SISTEMA_SOZINHO, mensagens)), Counter()
        if versao is Versao.RAG_SEM_VALIDADOR:
            return self.assistente.rascunho(pergunta), Counter()
        final = next(e for e in self.assistente.responder(pergunta) if isinstance(e, Final))
        v = final.resultado.verificado
        marcados = Counter(r.citacao.trecho for r in v.resultados if r.estado is E.DIVERGENTE)
        return v.texto_corrigido, marcados

    def _medir(self, versao: Versao, pergunta: Pergunta) -> Medida:
        m = Medida(versao, pergunta.id)
        custo_antes = self.medidor.total_usd
        self.medidor.sem_preco = False
        inicio = self.relogio()
        try:
            texto, marcados = self._responder(versao, pergunta.pergunta)
        except Exception as e:  # uma resposta que falha não para a rodada
            m.falha = type(e).__name__
            texto, marcados = None, Counter()
        m.latencia_ms = (self.relogio() - inicio) * 1000
        if not self.medidor.sem_preco:
            m.custo_usd = self.medidor.total_usd - custo_antes
        if texto is None:
            return m
        m.texto_exibido = texto
        m.resultados = tuple(self.assistente.validador.validar_texto(texto))  # só regras
        for r in m.resultados:
            if r.estado is E.REFERENCIA_GENERICA:
                continue
            m.estados[r.estado.name] += 1
            if r.estado in PROBLEMAS:
                m.problemas += 1
                if marcados[r.citacao.trecho] > 0:
                    marcados[r.citacao.trecho] -= 1
                else:
                    m.sem_aviso += 1
        return m

    def rodar(
        self,
        perguntas: Iterable[Pergunta],
        versoes: Iterable[Versao] = tuple(Versao),
        *,
        teto_usd: float | None = None,
    ) -> list[Medida]:
        """Alterna as versões em cada pergunta. Com `teto_usd`, nenhuma resposta começa depois
        que o gasto da rodada chega ao teto, nem depois de um uso sem preço (gasto sem medida)."""
        versoes = tuple(versoes)
        medidas: list[Medida] = []
        for p in perguntas:
            for v in versoes:
                if teto_usd is not None and (
                    self.medidor.total_usd >= teto_usd or self.medidor.gasto_desconhecido
                ):
                    return medidas
                medidas.append(self._medir(v, p))
        return medidas


def percentil(valores: list[float], q: float) -> float | None:
    if not valores:
        return None
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(q * len(ordenados)))]


def resumir(medidas: list[Medida]) -> dict[Versao, dict[str, Any]]:
    saida: dict[Versao, dict[str, Any]] = {}
    for v in Versao:
        todas = [m for m in medidas if m.versao is v]
        if not todas:
            continue
        ok = [m for m in todas if m.falha is None]
        estados: Counter[str] = Counter()
        for m in ok:
            estados.update(m.estados)
        citacoes = sum(estados.values())
        custos = [m.custo_usd for m in todas]
        latencias = [m.latencia_ms for m in ok]
        saida[v] = {
            "respostas": len(ok),
            "falhas": len(todas) - len(ok),
            "respostas_sem_citacao": sum(not m.estados for m in ok),
            "citacoes": citacoes,
            "por_estado": dict(sorted(estados.items())),
            "problemas": sum(m.problemas for m in ok),
            "sem_aviso": sum(m.sem_aviso for m in ok),
            "taxa_sem_aviso": sum(m.sem_aviso for m in ok) / citacoes if citacoes else None,
            "latencia_p50_ms": percentil(latencias, 0.5),
            "latencia_p95_ms": percentil(latencias, 0.95),
            "custo_medio_usd": (
                sum(c for c in custos if c is not None) / len(custos)
                if all(c is not None for c in custos)
                else None
            ),
        }
    return saida


def _num(x: float | None, formato: str) -> str:
    return "—" if x is None else format(x, formato)


def relatorio_md(r: Mapping[Versao, Mapping[str, Any]], data: str, n_perguntas: int) -> str:
    """Só números: nenhuma resposta gerada vai para o relatório."""
    linhas = [
        f"# Linhas de base (RN-807) — {data}",
        "",
        f"{n_perguntas} perguntas; as três versões usam o mesmo modelo.",
        "",
        "| Versão | Respostas | Falhas | Citações | Não conferem | Sem aviso | "
        "Sem aviso / citações | Latência p50 / p95 | Custo médio |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for v, x in r.items():
        lat = f"{_num(x['latencia_p50_ms'], '.0f')} ms / {_num(x['latencia_p95_ms'], '.0f')} ms"
        taxa = _num(None if x["taxa_sem_aviso"] is None else 100 * x["taxa_sem_aviso"], ".1f")
        linhas.append(
            f"| {v.value} | {x['respostas']} | {x['falhas']} | {x['citacoes']} | "
            f"{x['problemas']} | {x['sem_aviso']} | {taxa}% | {lat} | "
            f"US$ {_num(x['custo_medio_usd'], '.4f')} |"
        )
    linhas += ["", "## Estados no texto exibido", ""]
    for v, x in r.items():
        estados = ", ".join(f"{k}: {n}" for k, n in x["por_estado"].items()) or "nenhuma citação"
        linhas.append(
            f"- **{v.value}:** {estados}; respostas sem citação: {x['respostas_sem_citacao']}."
        )
    linhas += [
        "",
        "## Como ler",
        "",
        "- **Não conferem:** citações do texto exibido que o validador marca como DIVERGENTE "
        "ou CORRIGIDA. **Sem aviso:** as que chegariam ao usuário sem marca; no RAG com "
        "validador, as DIVERGENTE são marcadas e as corrigidas já saem trocadas.",
        "- A medida é feita pelo próprio validador (só regras), então mede o que ele reconhece. "
        "Uma medida independente depende das respostas rotuladas à mão (RN-802).",
        "- FORA_DA_BASE não é erro (RN-407). Número trocado sem texto entre aspas passa como "
        "CONFERIDA: é o T8, medido à parte na amostra rotulada (RN-408).",
        "- O LLM sozinho usa um prompt próprio (sem contexto); as duas versões de RAG usam o "
        "mesmo pedido.",
        "- Latência só das respostas sem falha; percentil pelo posto mais próximo (com poucas "
        "respostas, a p95 é o máximo). O custo médio divide o gasto por todas as respostas, "
        "com as que falharam.",
        "",
    ]
    return "\n".join(linhas)


def amostra_t8(medidas: list[Medida], indice: IndiceBase) -> list[dict[str, Any]]:
    """RN-408 e RN-802: as citações CONFERIDA do texto exibido, com a frase da afirmação e o
    texto oficial (da base), para uma pessoa rotular SUSTENTA ou NAO_SUSTENTA."""
    linhas = []
    vistos: set[tuple[str, str]] = set()  # a mesma afirmação, no mesmo dispositivo, uma vez só
    for m in medidas:
        for i, r in enumerate(m.resultados):
            if r.estado is not E.CONFERIDA or r.dispositivo_id is None:
                continue
            afirmacao = frase_da_afirmacao(m.texto_exibido, r.citacao).strip()
            sem_palavras = not any(ch.isalnum() for ch in afirmacao)
            if sem_palavras or (r.dispositivo_id, afirmacao) in vistos:
                continue
            vistos.add((r.dispositivo_id, afirmacao))
            linhas.append(
                {
                    "id": f"{m.pergunta_id}-{m.versao.name.lower()}-{i}",
                    "versao": m.versao.value,
                    "pergunta_id": m.pergunta_id,
                    "dispositivo_id": r.dispositivo_id,
                    "afirmacao": afirmacao,
                    "texto_oficial": indice.texto_integral(r.dispositivo_id),
                    "rotulo": None,
                }
            )
    return linhas


def _montar(medidor: MedidorDeRodada) -> Assistente:  # pragma: no cover - usa o provedor
    """Falta de preço para um modelo usado levanta erro: o teto da rodada não mediria o gasto."""
    from avaliacao.rodar import CONSULTAS, DIR_BASE
    from ipsis.api.ambiente import carregar_ambiente, criar_cliente_llm, precos_por_modelo
    from ipsis.api.main import _embutidor
    from ipsis.base.lexml import ConsultaGuardada, ConsultaNormasLexml, ResolverLexml
    from ipsis.base.repositorio import SqliteRepositorio
    from ipsis.config import carregar_config
    from ipsis.llm.extrator import ExtratorPorLLM
    from ipsis.rag.busca import BuscaHibrida
    from ipsis.validador.validador import Validador

    ambiente = carregar_ambiente()
    medidor.precos.update(precos_por_modelo(ambiente))
    faltam = {ambiente.llm_modelo, ambiente.llm_modelo_extracao} - medidor.precos.keys()
    if faltam:
        raise RuntimeError(f"sem preço para {sorted(faltam)}: defina IPSIS_LLM_PRECO_*_USD_MTOK")
    indice = IndiceBase(SqliteRepositorio.construir(DIR_BASE))
    busca = BuscaHibrida(indice, _embutidor(ambiente), dir_cache=ambiente.dir_cache / "rag")
    consulta = ConsultaNormasLexml(ConsultaGuardada(CONSULTAS, ResolverLexml()))
    validador = Validador(indice, consulta, carregar_config(), busca=busca)

    gerador = criar_cliente_llm(ambiente, extracao=False, medidor=medidor.registrar)
    extrator = ExtratorPorLLM(criar_cliente_llm(ambiente, extracao=True, medidor=medidor.registrar))
    return Assistente(validador, busca, gerador, extrator)


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - usa o provedor
    from ipsis.ingestao.coleta import hoje_no_brasil

    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--perguntas", type=Path, default=PERGUNTAS)
    p.add_argument("--saida", type=Path, default=DIR_RELATORIOS)
    p.add_argument("--limite", type=int, help="só as primeiras N perguntas")
    p.add_argument(
        "--teto-usd",
        type=float,
        required=True,
        help="obrigatório: nenhuma resposta começa depois deste gasto",
    )
    a = p.parse_args(argv)
    from ipsis.api.ambiente import carregar_ambiente, chave_do_provedor

    chave = chave_do_provedor(carregar_ambiente())
    if not os.environ.get(chave):
        print(f"defina {chave}: as linhas de base chamam o provedor")
        return 2

    medidor = MedidorDeRodada({})
    assistente = _montar(medidor)
    perguntas = ler_perguntas(a.perguntas)[: a.limite]
    medidas = Rodada(assistente, medidor).rodar(perguntas, teto_usd=a.teto_usd)
    r = resumir(medidas)
    data = hoje_no_brasil().isoformat()
    a.saida.mkdir(parents=True, exist_ok=True)
    (a.saida / f"linhas_de_base-{data}.md").write_text(
        relatorio_md(r, data, len(perguntas)), encoding="utf-8"
    )
    (a.saida / "linhas_de_base.json").write_text(
        json.dumps({v.value: x for v, x in r.items()}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    amostra = amostra_t8(medidas, assistente.validador.indice)
    with (a.saida / f"t8_amostra-{data}.jsonl").open("w", encoding="utf-8") as f:
        for linha in amostra:
            f.write(json.dumps(linha, ensure_ascii=False) + "\n")
    for v, x in r.items():
        print(
            f"{v.value}: {x['citacoes']} citações, {x['problemas']} não conferem, "
            f"{x['sem_aviso']} sem aviso"
        )
    print(f"gasto da rodada: US$ {medidor.total_usd:.4f}; amostra T8: {len(amostra)} linhas")
    return 0


if __name__ == "__main__":
    sys.exit(main())
