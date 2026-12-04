"""RN-505: o texto do usuário só muda nas correções marcadas (RN-502: o original é preservado
no resultado)."""

from dataclasses import dataclass, replace

from ipsis.citacoes.escrita import escrever_id
from ipsis.dominio import Aviso, EstadoCitacao, ResultadoValidacao, TipoErro
from ipsis.validador.explicacoes import Motivo, explicar


@dataclass(frozen=True, slots=True)
class TextoVerificado:
    """Resultado do modo Verificar texto (RN-505)."""

    resultados: tuple[ResultadoValidacao, ...]
    texto_corrigido: str


def count_by_state(results: tuple[ResultadoValidacao, ...]) -> dict[EstadoCitacao, int]:
    """RN-607: citations per state, every state present (zero when absent)."""
    counts = dict.fromkeys(EstadoCitacao, 0)
    for r in results:
        counts[r.estado] += 1
    return counts


def _intervalo(r: ResultadoValidacao) -> tuple[int, int] | None:
    """Onde a correção entra: o texto entre aspas no T5; o trecho da citação no T3, T4 e T7."""
    c, correcao = r.citacao, r.correcao
    assert correcao is not None
    if correcao.motivo is TipoErro.T5:
        if c.inicio_texto_citado is None or c.fim_texto_citado is None:
            return None
        return c.inicio_texto_citado, c.fim_texto_citado
    return c.inicio, c.fim


def _sem_correcao(r: ResultadoValidacao, max_candidatos: int) -> ResultadoValidacao:
    """RN-503: a correção que não dá para aplicar com segurança vira DIVERGENTE."""
    assert r.correcao is not None
    alvo = r.correcao.dispositivo_id
    return replace(
        r,
        estado=EstadoCitacao.DIVERGENTE,
        dispositivo_id=None,
        dispositivo_trecho_id=None,
        correcao=None,
        candidatos=(alvo,)[:max_candidatos],
        avisos=tuple(a for a in r.avisos if a is not Aviso.ALTERACAO_RECENTE),
        explicacao=explicar(Motivo.CORRECAO_NAO_APLICAVEL, novo=escrever_id(alvo)),
    )


def aplicar_correcoes(
    texto: str, resultados: list[ResultadoValidacao], *, max_candidatos: int
) -> tuple[list[ResultadoValidacao], str]:
    """RN-505. Cada correção troca só o seu intervalo; o resto do texto fica igual. Uma
    correção cujo original não está no lugar esperado, ou que se sobrepõe a outra, vira
    DIVERGENTE (RN-503)."""
    intervalos: dict[int, tuple[int, int]] = {}
    ruins: set[int] = set()
    for i, r in enumerate(resultados):
        if r.estado is not EstadoCitacao.CORRIGIDA or r.correcao is None:
            continue
        iv = _intervalo(r)
        if iv is None or texto[iv[0] : iv[1]] != r.correcao.original:
            ruins.add(i)
            continue
        intervalos[i] = iv
    for i, (a, b) in intervalos.items():
        for j, (x, y) in intervalos.items():
            if i != j and a < y and x < b:
                ruins.update((i, j))
    saida = [
        _sem_correcao(r, max_candidatos) if i in ruins else r for i, r in enumerate(resultados)
    ]
    corrigido = texto
    validos = sorted(((iv, i) for i, iv in intervalos.items() if i not in ruins), reverse=True)
    for (a, b), i in validos:
        correcao = saida[i].correcao
        assert correcao is not None
        corrigido = corrigido[:a] + correcao.novo + corrigido[b:]
    return saida, corrigido
