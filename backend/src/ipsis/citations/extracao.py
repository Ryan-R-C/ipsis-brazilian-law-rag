"""Extração de citações (RN-201 a RN-208).

Regras primeiro (`extrair_por_regra`); o LLM só nas frases com indício de citação que as regras
não reconheceram (`extrair`). Decisões da etapa 4 que as RN não fixam:
- parágrafo é o trecho entre quebras de linha (RN-204);
- itens de lista ou intervalo não recebem texto citado, e aspas vizinhas de duas citações na
  mesma frase ficam sem dono (RN-206): evita que o texto de um dispositivo vá para outro;
- citações dentro de um trecho entre aspas não são extraídas (são remissões do texto citado);
- "desta Lei", "do mesmo Código" e semelhantes contam como sem diploma, e herdam (RN-204);
- cada item de lista ou intervalo leva o trecho da citação inteira.
"""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Protocol

from ipsis.citations.diplomas import LeitorDeDiploma, Mencao
from ipsis.citations.dispositivos import (
    INICIO_DE_CADEIA,
    Cadeia,
    LeitorDeDispositivo,
    Nivel,
    Unidade,
    Valor,
    escrever,
    fim_do_sufixo,
    sufixo_lido,
)
from ipsis.citations.normalizacao import ler_dispositivo
from ipsis.citations.numeros import numero_legal, numeros_escritos
from ipsis.citations.texto import dobrar, frases, paragrafos, regioes_entre_aspas, termina_frase
from ipsis.config import carregar_config
from ipsis.domain import Citacao, MetodoExtracao, TipoCitacao

log = logging.getLogger(__name__)

_LIGA_DIPLOMA = re.compile(r"(?:\s*,)?\s*(?P<prep>d[oa]s?\s+)?")
_LISTA_NO_SINGULAR = re.compile(r"\s+(?:e|ou|a|ate)\s+\d")
_ANAFORA = re.compile(
    r"(?:\s*,)?\s+(?:"
    r"d[oa]s?\s+(?:mesm|referid|citad|aludid|supracitad)[oa]s?\s+"
    r"(?:lei|codigo|diploma|constituicao|carta|consolidacao|estatuto|norma|texto)"
    r"|dest[ea]s?\s+(?:lei|codigo|diploma|constituicao|carta|consolidacao|estatuto|norma)"
    r"|d[oa]\s+(?:lei|codigo|diploma|norma)"
    r")(?![a-z])"
)
_JUNCAO_DE_LISTA = re.compile(r"\s*(?:,\s*(?:(?:e|ou)\s+)?|(?:e|ou)\s+)")
_DIPLOMA_PRIMEIRO = re.compile(r"\s*,?\s*")
# Artigo sem rótulo ("6º", "1.015 do", "6º-A"); não "6 meses" nem um ano ("1988 da").
_VAL_ARTIGO_SOLTO = re.compile(
    r"(?P<num>\d{1,3}(?:\.\d{3})*)(?:\s?[º°ª])?(?:[-–](?P<suf>[a-z](?:[-–][a-z])*))?"
    r"(?:(?<=[º°ª])|(?<=[-–][a-z])|(?=\s+d[oa]s?\s))(?![a-z0-9])"
)
# Grupos da lista mista ficam longe dos índices que o passo 3 usa como grupo.
_GRUPO_DE_LISTA_MISTA = 1_000_000
_INICIO_DE_PALAVRA = re.compile(r"(?<![\w/])\w")
# RN-201: indícios de citação.
_INDICIO = re.compile(
    r"(?<![a-z0-9])(?:arts?|artigos?|incisos?|alineas?|leis?|decretos?)(?![a-z])|§"
)


@dataclass(slots=True)
class _Achado:
    """Uma cadeia de dispositivos e o diploma dela, como achados no parágrafo."""

    cadeia: Cadeia
    inicio: int  # do trecho (inclui o diploma, quando ele vem antes)
    fim: int  # do trecho (inclui o diploma ou a anáfora, quando vêm depois)
    diploma: Mencao | None = None
    anafora: bool = False
    grupo: int = -1  # achados da mesma lista ("art. 186 e art. 187 do CC") dividem o grupo
    aspas: list[tuple[int, int]] = field(default_factory=list)
    solto: bool = False  # artigo sem rótulo numa lista ("arts. 5º, § 2º e 6º"): escrito por extenso


@dataclass(slots=True)
class _Unidade:
    """Unidade para o RN-206: um grupo de citação específica ou uma referência genérica."""

    inicio: int
    fim: int
    simples: bool  # uma só citação específica, que pode receber texto citado
    achados: list[_Achado]


def _dentro(p: int, regioes: list[tuple[int, int]]) -> bool:
    return any(a <= p < b for a, b in regioes)


def extrair_por_regra(texto: str, *, max_intervalo: int | None = None) -> list[Citacao]:
    """RN-202 a RN-207: citações reconhecidas por regra, em ordem de posição."""
    maximo = carregar_config().max_intervalo if max_intervalo is None else max_intervalo
    f = dobrar(texto)
    citacoes: list[Citacao] = []
    for ini, fim in paragrafos(texto):
        citacoes.extend(_extrair_paragrafo(texto, f, ini, fim, maximo))
    return citacoes


def _extrair_paragrafo(texto: str, f: str, ini: int, fim: int, maximo: int) -> list[Citacao]:
    aspas = regioes_entre_aspas(texto, ini, fim)
    diplomas = LeitorDeDiploma(f, texto)

    def e_diploma(p: int, limite: int) -> bool:
        m = diplomas.mencao(p, limite, junto_de_dispositivo=True, aceita_romano=False)
        return m is not None

    leitor = LeitorDeDispositivo(f, texto, e_diploma)

    # 1. Cadeias de dispositivos, com o diploma que vem depois delas (ou a anáfora).
    achados: list[_Achado] = []
    cursor = ini
    for m in INICIO_DE_CADEIA.finditer(f, ini, fim):
        p = m.start()
        if p < cursor or _dentro(p, aspas):
            continue
        cadeia = leitor.cadeia(p, fim)
        if cadeia is None:
            continue
        mencao = _diploma_depois(f, cadeia, fim, aspas, diplomas)
        if mencao is None and _LISTA_NO_SINGULAR.match(f, cadeia.fim, fim):
            # "art. 186 e 187 do CC": lista com o artigo no singular, só se o diploma vem depois.
            larga = leitor.cadeia(p, fim, lista_no_singular=True)
            m_larga = _diploma_depois(f, larga, fim, aspas, diplomas) if larga else None
            if larga is not None and m_larga is not None:
                cadeia, mencao = larga, m_larga
        if mencao is None:
            soltos = _artigos_soltos(f, texto, cadeia, fim)
            m_soltos = _diploma_depois(f, soltos[-1], fim, aspas, diplomas) if soltos else None
            if m_soltos is not None:
                # "arts. 5º, § 2º e 6º da CF": o 6º é outro artigo da lista (etapa 6). O grupo
                # nasce aqui, para nenhum item virar citação simples e levar aspas (RN-206).
                grupo = _GRUPO_DE_LISTA_MISTA + len(achados)
                achados.append(_Achado(cadeia, cadeia.inicio, cadeia.fim, grupo=grupo))
                for s in soltos[:-1]:
                    achados.append(_Achado(s, s.inicio, s.fim, grupo=grupo, solto=True))
                ultimo = soltos[-1]
                achados.append(
                    _Achado(ultimo, ultimo.inicio, m_soltos.fim, m_soltos, grupo=grupo, solto=True)
                )
                cursor = m_soltos.fim
                continue
        achado = _Achado(cadeia, cadeia.inicio, cadeia.fim)
        if mencao is not None:
            achado.diploma, achado.fim = mencao, mencao.fim
        elif anafora := _ANAFORA.match(f, cadeia.fim, fim):
            achado.anafora, achado.fim = True, anafora.end()
        achados.append(achado)
        cursor = achado.fim

    # 2. Menções soltas: diploma antes da cadeia ("CF/88, art. 5º") ou referência genérica.
    ocupado = [(x.inicio, x.fim) for x in achados]
    soltas: list[Mencao] = []
    cursor = ini
    for m in _INICIO_DE_PALAVRA.finditer(f, ini, fim):
        p = m.start()
        if p < cursor or _dentro(p, aspas) or _dentro(p, ocupado):
            continue
        mencao = diplomas.mencao(p, fim, junto_de_dispositivo=False)
        if mencao is None or any(a < mencao.fim and p < b for a, b in ocupado):
            continue
        cursor = mencao.fim
        seguinte = _DIPLOMA_PRIMEIRO.match(f, mencao.fim, fim)
        alvo = next((x for x in achados if seguinte and x.inicio == seguinte.end()), None)
        if alvo is not None and alvo.diploma is None and not alvo.anafora:
            alvo.diploma, alvo.inicio = mencao, mencao.inicio
        else:
            soltas.append(mencao)

    # 3. Lista de cadeias que divide o diploma final ("art. 186 e art. 187 do CC").
    for i in range(len(achados) - 1, 0, -1):
        a, b = achados[i - 1], achados[i]
        if a.diploma is None and not a.anafora and b.diploma is not None:
            juncao = _JUNCAO_DE_LISTA.fullmatch(f, a.cadeia.fim, b.inicio)
            if juncao:
                b.grupo = b.grupo if b.grupo >= 0 else i
                a.grupo = b.grupo
                a.diploma = b.diploma

    # 4. RN-204: herança do último diploma citado no parágrafo.
    mencoes = sorted(
        [x.diploma for x in achados if x.diploma is not None] + soltas, key=lambda m: m.fim
    )
    for x in achados:
        if x.diploma is None:
            anteriores = [m for m in mencoes if m.fim <= x.inicio]
            if anteriores:
                x.diploma = anteriores[-1]

    # 5. RN-206: texto citado.
    unidades = _unidades(achados, soltas)
    _atribuir_aspas(texto, unidades, aspas)

    # 6. As citações.
    saida: list[tuple[int, Citacao]] = []
    for u in unidades:
        for x in u.achados:
            saida.extend(_citacoes_do_achado(texto, x, u, maximo))
        if not u.achados:
            saida.append(
                (
                    u.inicio,
                    Citacao(
                        u.inicio,
                        u.fim,
                        texto[u.inicio : u.fim],
                        TipoCitacao.GENERICA,
                        texto[u.inicio : u.fim],
                        None,
                        None,
                        MetodoExtracao.REGRA,
                    ),
                )
            )
    return [c for _, c in sorted(saida, key=lambda t: t[0])]


def _diploma_depois(
    f: str, cadeia: Cadeia, fim: int, aspas: list[tuple[int, int]], diplomas: LeitorDeDiploma
) -> Mencao | None:
    """Diploma escrito logo depois da cadeia ("art. 186 do CC", "art. 5º, LXXVIII, da CF")."""
    liga = _LIGA_DIPLOMA.match(f, cadeia.fim, fim)
    if liga is None or liga.end() == cadeia.fim or _dentro(liga.end(), aspas):
        return None
    return diplomas.mencao(
        liga.end(), fim, junto_de_dispositivo=True, apos_preposicao=bool(liga["prep"])
    )


_ARTIGOS_NO_PLURAL = re.compile(r"(?:arts\.?|artigos)(?![a-z])")


def _artigos_soltos(f: str, texto: str, cadeia: Cadeia, fim: int) -> list[Cadeia]:
    """Números soltos depois de uma cadeia que começa por "arts." no plural com um só artigo
    lido e tem desdobramento ("arts. 5º, § 2º e 6º"): cada número é mais um artigo da lista.
    Quem chama só aceita se o diploma vier logo depois do último."""
    primeira = cadeia.unidades[0]
    if (
        primeira.nivel is not Nivel.ARTIGO
        or len(primeira.valores) != 1
        or len(cadeia.unidades) < 2
        or not _ARTIGOS_NO_PLURAL.match(f, primeira.inicio)
    ):
        return []
    soltos: list[Cadeia] = []
    p = cadeia.fim
    while (s := _JUNCAO_DE_LISTA.match(f, p, fim)) and s.end() > p:
        m = _VAL_ARTIGO_SOLTO.match(f, s.end(), fim)
        if m is None:
            break
        q = fim_do_sufixo(m, texto, fim)  # RN-302 v1.6
        v = Valor(
            texto[m.start() : q],
            numero=numero_legal(m["num"]),
            sufixo=sufixo_lido(m, texto, q),
        )
        soltos.append(Cadeia([Unidade(Nivel.ARTIGO, [v], m.start(), q)], m.start(), q))
        p = q
    return soltos


def _unidades(achados: list[_Achado], soltas: list[Mencao]) -> list[_Unidade]:
    unidades: list[_Unidade] = []
    grupos: dict[int, _Unidade] = {}
    for x in achados:
        if x.grupo >= 0:
            u = grupos.get(x.grupo)
            if u is None:
                u = grupos[x.grupo] = _Unidade(x.inicio, x.fim, False, [])
                unidades.append(u)
            u.inicio, u.fim = min(u.inicio, x.inicio), max(u.fim, x.fim)
            u.achados.append(x)
        else:
            unidades.append(_Unidade(x.inicio, x.fim, not x.cadeia.multipla, [x]))
    unidades += [_Unidade(m.inicio, m.fim, False, []) for m in soltas]
    return sorted(unidades, key=lambda u: u.inicio)


def _atribuir_aspas(texto: str, unidades: list[_Unidade], aspas: list[tuple[int, int]]) -> None:
    """RN-206: as aspas ficam com a citação imediatamente antes ou depois, na mesma frase, sem
    outra citação nem outras aspas no meio; se as duas vizinhas servem, com nenhuma."""
    for a, b in aspas:
        antes = [u for u in unidades if u.fim <= a]
        depois = [u for u in unidades if u.inicio >= b]
        candidatas = []
        if antes:
            u = antes[-1]
            meio = texto[u.fim : a]
            if not termina_frase(meio) and not any(u.fim <= x < a for x, _ in aspas):
                candidatas.append(u)
        # Aspas que terminam em ponto final encerram a frase: a citação depois é de outra.
        fecha_frase = texto[a + 1 : b - 1].rstrip()[-1:] in (".", "!", "?")
        if depois and not fecha_frase:
            u = depois[0]
            meio = texto[b : u.inicio]
            if not termina_frase(meio) and not any(b <= x < u.inicio for x, _ in aspas):
                candidatas.append(u)
        if len(candidatas) == 1 and candidatas[0].simples:
            candidatas[0].achados[0].aspas.append((a, b))


def _citacoes_do_achado(
    texto: str, x: _Achado, u: _Unidade, maximo: int
) -> list[tuple[int, Citacao]]:
    inicio, fim = u.inicio, u.fim
    diploma = texto[x.diploma.inicio : x.diploma.fim] if x.diploma else None
    texto_citado = None
    posicao: tuple[int | None, int | None] = (None, None)
    if u.simples and len(x.aspas) == 1:
        a, b = x.aspas[0]
        texto_citado = texto[a + 1 : b - 1]
        posicao = (a + 1, b - 1)
    caminhos = x.cadeia.caminhos(maximo)
    resultado = []
    for caminho in caminhos:
        if len(caminhos) == 1 and not x.cadeia.multipla and not x.solto:
            escrito = texto[x.cadeia.inicio : x.cadeia.fim]
        else:
            escrito = escrever(caminho)
        resultado.append(
            (
                inicio,
                Citacao(
                    inicio,
                    fim,
                    texto[inicio:fim],
                    TipoCitacao.ESPECIFICA,
                    diploma,
                    escrito,
                    texto_citado,
                    MetodoExtracao.REGRA,
                    *posicao,
                ),
            )
        )
    return resultado


# --- RN-201 e RN-208: extração por LLM -----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class CitacaoLLM:
    """Uma citação devolvida pelo LLM: o trecho exato da frase e as partes como escritas."""

    trecho: str
    diploma_escrito: str | None
    dispositivo_escrito: str | None
    texto_citado: str | None


class ExtratorLLM(Protocol):
    """RN-201: extrai citações de uma frase. Implementado em `llm/` (etapa 7); falso nos testes."""

    def extrair(self, trecho: str) -> Sequence[CitacaoLLM]: ...


@dataclass(frozen=True, slots=True)
class ResultadoExtracao:
    citacoes: tuple[Citacao, ...]
    falhas_llm: int = 0  # RN-208: trechos ignorados por falha ou formato inválido
    trechos_sem_llm: int = 0  # trechos com indício que ficaram sem LLM (nenhum extrator)


class _FormatoInvalido(ValueError):
    pass


def _cobre(spans: list[tuple[int, int]], p: int) -> bool:
    return any(a <= p < b for a, b in spans)


def extrair(
    texto: str,
    *,
    extrator_llm: ExtratorLLM | None = None,
    max_intervalo: int | None = None,
) -> ResultadoExtracao:
    """RN-201: regras primeiro; o LLM só nas frases com indício de citação fora do que as regras
    reconheceram. RN-208: falha ou formato inválido do LLM ignora a frase, sem bloquear o resto.
    """
    por_regra = extrair_por_regra(texto, max_intervalo=max_intervalo)
    especificas = [(c.inicio, c.fim) for c in por_regra if c.tipo is TipoCitacao.ESPECIFICA]
    cobertos = [(c.inicio, c.fim) for c in por_regra]
    f = dobrar(texto)
    novas: list[Citacao] = []
    falhas = sem_llm = 0
    for ini, fim in paragrafos(texto):
        aspas = regioes_entre_aspas(texto, ini, fim)
        for a, b in frases(texto, ini, fim, aspas):
            soltos = [
                m.start()
                for m in _INDICIO.finditer(f, a, b)
                if not _cobre(cobertos, m.start()) and not _cobre(aspas, m.start())
            ]
            if not soltos:
                continue
            if extrator_llm is None:
                sem_llm += 1
                continue
            try:
                novas += _citacoes_do_llm(texto, a, b, aspas, extrator_llm.extrair(texto[a:b]))
            except Exception as e:  # RN-208: qualquer falha do LLM só ignora o trecho
                falhas += 1
                log.warning("extração por LLM ignorada: %s", type(e).__name__)  # RN-701: sem texto
    novas = [c for c in novas if not any(c.inicio < y and x < c.fim for x, y in especificas)]
    # A genérica dentro de uma citação específica do LLM dá lugar a ela.
    mantidas = [
        c
        for c in por_regra
        if c.tipo is TipoCitacao.ESPECIFICA
        or not any(n.inicio <= c.inicio and c.fim <= n.fim for n in novas)
    ]
    todas = sorted(mantidas + _herdar(texto, mantidas, novas), key=lambda c: c.inicio)
    return ResultadoExtracao(tuple(todas), falhas, sem_llm)


def _citacoes_do_llm(
    texto: str, a: int, b: int, aspas: list[tuple[int, int]], resposta: Sequence[CitacaoLLM]
) -> list[Citacao]:
    """RN-208: formato inválido ignora a frase. O trecho, o diploma e o texto citado precisam
    estar no texto do usuário como escritos: o LLM não decide o que foi citado (RN-401)."""
    if not isinstance(resposta, list | tuple):
        raise _FormatoInvalido("resposta não é lista")
    citacoes = []
    for item in resposta:
        if not isinstance(item, CitacaoLLM) or not item.trecho:
            raise _FormatoInvalido("item inválido")
        p = texto.find(item.trecho, a, b)
        if p < 0:
            raise _FormatoInvalido("trecho fora da frase")
        if item.dispositivo_escrito is not None:
            lido = ler_dispositivo(item.dispositivo_escrito)
            if lido is None or lido[0] is None:
                raise _FormatoInvalido("dispositivo ilegível")
            if not _dispositivo_no_trecho(lido[0], item.trecho):
                raise _FormatoInvalido("dispositivo fora do trecho")
        if item.diploma_escrito is None and item.dispositivo_escrito is None:
            raise _FormatoInvalido("citação vazia")
        if item.diploma_escrito is not None and item.diploma_escrito not in item.trecho:
            raise _FormatoInvalido("diploma fora do trecho")
        posicao: tuple[int | None, int | None] = (None, None)
        if item.texto_citado is not None:
            entre = [
                (x + 1, y - 1)
                for x, y in aspas
                if a <= x and y <= b and texto[x + 1 : y - 1] == item.texto_citado
            ]
            if not entre:
                raise _FormatoInvalido("texto citado não está entre aspas na frase")  # RN-206
            posicao = entre[0]
        citacoes.append(
            Citacao(
                p,
                p + len(item.trecho),
                item.trecho,
                TipoCitacao.ESPECIFICA if item.dispositivo_escrito else TipoCitacao.GENERICA,
                item.diploma_escrito,
                item.dispositivo_escrito,
                item.texto_citado,
                MetodoExtracao.LLM,
                *posicao,
            )
        )
    return citacoes


_SEGMENTO = re.compile(r"(art|par|inc|ali|item)(\d+|unico|[a-z])([A-Z]?)$")


def _dispositivo_no_trecho(caminho: str, trecho: str) -> bool:
    """Trava da extração por LLM (decisão do usuário, etapa 7): cada número do dispositivo que o
    LLM leu tem de estar escrito no trecho (em algarismos, romanos ou por extenso), assim como
    o "único" do parágrafo único, a letra da alínea e o sufixo do artigo. Senão, o LLM pode ter
    trocado o número, e a frase é ignorada (RN-208)."""
    f = dobrar(trecho)
    numeros = numeros_escritos(trecho, f)
    for seg in caminho.split("."):
        if seg == "cpt":
            continue
        m = _SEGMENTO.match(seg)
        if m is None:
            return False
        nivel, valor, sufixo = m[1], m[2], m[3]
        if valor == "unico":
            if "unico" not in f:
                return False
        elif nivel == "ali":
            if not re.search(rf"\balinea\s+{valor}\b|\b{valor}\)", f):
                return False
        elif int(valor) not in numeros:
            return False
        if sufixo and not re.search(rf"[\d.]+\D?\s*[-–]\s*{sufixo.lower()}\b", f):
            return False
    return True


def _herdar(texto: str, por_regra: list[Citacao], novas: list[Citacao]) -> list[Citacao]:
    """RN-204 também para o que veio do LLM: sem diploma, herda o último do parágrafo."""
    pars = paragrafos(texto)

    def paragrafo(c: Citacao) -> int:
        return next((i for i, (a, b) in enumerate(pars) if a <= c.inicio < b), -1)

    todas = sorted(por_regra + novas, key=lambda c: c.inicio)
    resultado = []
    for c in novas:
        if c.diploma_escrito is None and c.dispositivo_escrito is not None:
            anteriores = [
                d
                for d in todas
                if d.fim <= c.inicio
                and d.diploma_escrito is not None
                and paragrafo(d) == paragrafo(c)
            ]
            if anteriores:
                c = replace(c, diploma_escrito=anteriores[-1].diploma_escrito)
        resultado.append(c)
    return resultado
