"""Validação de citações (RN-401 a RN-407) e correção (RN-501 a RN-503, RN-506).

Sem I/O direto: recebe o índice da base (montado de um `RepositorioBase`) e a `ConsultaNormas`.
Determinístico (RN-401): nenhuma chamada a LLM, nenhuma aleatoriedade, nenhuma data do relógio
(o ALTERACAO_RECENTE conta a partir da data da base).
"""

import logging
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date
from typing import Protocol

from ipsis.base.diplomas_rn import DIPLOMAS_REVOGADOS
from ipsis.base.ids import canonizar_id
from ipsis.citacoes.diplomas import NormaEscrita
from ipsis.citacoes.escrita import escrever_id
from ipsis.citacoes.extracao import ExtratorLLM, extrair
from ipsis.citacoes.normalizacao import CitacaoNormalizada, normalizar
from ipsis.citacoes.texto import frases, paragrafos, regioes_entre_aspas
from ipsis.config import Config, carregar_config
from ipsis.dominio import (
    Aviso,
    Citacao,
    Correcao,
    EstadoCitacao,
    MetodoExtracao,
    TipoCitacao,
    TipoDiploma,
    TipoErro,
)
from ipsis.dominio import ResultadoValidacao as Resultado
from ipsis.validador.aplicacao import TextoVerificado, aplicar_correcoes
from ipsis.validador.comparacao import contar_palavras, normalizar_citado, similaridade
from ipsis.validador.explicacoes import LIMITE, Motivo, explicar
from ipsis.validador.indice import IndiceBase, segmentos_sem_ordem

log = logging.getLogger(__name__)

CONFERIDA = EstadoCitacao.CONFERIDA
CORRIGIDA = EstadoCitacao.CORRIGIDA
DIVERGENTE = EstadoCitacao.DIVERGENTE
FORA_DA_BASE = EstadoCitacao.FORA_DA_BASE


class ConsultaNormas(Protocol):
    """Metadados do LexML para o passo 1 da RN-402. None: indisponível ou inconclusivo (1c)."""

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None: ...


class BuscaAfirmacao(Protocol):
    """RN-405: busca lexical e semântica da frase da afirmação no diploma. Devolve IDs de
    dispositivos, do mais para o menos parecido. Implementada no RAG (`ipsis.rag`); só ordena
    candidatos, nunca decide estado (RN-401)."""

    def buscar(self, frase: str, diploma_id: str) -> list[str]: ...


@dataclass(frozen=True, slots=True)
class Validador:
    """RN-402. `validar` aplica os passos em ordem; a primeira condição atendida decide."""

    indice: IndiceBase
    consulta: ConsultaNormas
    config: Config = field(default_factory=carregar_config)
    busca: BuscaAfirmacao | None = None  # RN-405; sem ela, só similaridade e vizinhos

    # --- Entrada -------------------------------------------------------------------------------

    def verificar_texto(
        self,
        texto: str,
        *,
        hoje: date | None = None,
        extrator_llm: ExtratorLLM | None = None,
    ) -> TextoVerificado:
        """RN-505: modo Verificar texto. Valida e aplica as correções; sem regeneração."""
        resultados, corrigido = aplicar_correcoes(
            texto,
            self.validar_texto(texto, hoje=hoje, extrator_llm=extrator_llm),
            max_candidatos=self.config.max_candidatos,
        )
        return TextoVerificado(tuple(resultados), corrigido)

    def validar_texto(
        self,
        texto: str,
        *,
        hoje: date | None = None,
        extrator_llm: ExtratorLLM | None = None,
    ) -> list[Resultado]:
        """Extração (RN-201: regras primeiro; o LLM, se houver, só no que elas não reconheceram),
        normalização (RN-3xx) e validação de cada citação expandida (RN-403)."""
        referencia = hoje or self.indice.data_base
        extracao = extrair(
            texto, extrator_llm=extrator_llm, max_intervalo=self.config.max_intervalo
        )
        resultados = []
        for c in extracao.citacoes:
            try:
                n = normalizar(c, hoje=referencia)
            except Exception as e:  # RN-503
                log.warning("falha na normalização: %s", type(e).__name__)  # sem texto (RN-701)
                resultados.append(_erro_interno(c))
                continue
            resultados.append(self.validar(n, frase=frase_da_afirmacao(texto, c)))
        return _sem_correcao_em_trecho_compartilhado(resultados, self.config.max_candidatos)

    def validar(self, n: CitacaoNormalizada, *, frase: str = "") -> Resultado:
        """RN-402; RN-503: qualquer exceção resulta em DIVERGENTE. `frase` é a frase da
        afirmação, sem a citação, para a busca de candidatos (RN-405)."""
        try:
            r = self._validar(n, frase)
            if r.estado is CORRIGIDA and n.citacao.metodo_extracao is MetodoExtracao.LLM:
                r = _sem_correcao_do_llm(r, self.config.max_candidatos)
            return self._aviso_recente(r)
        except Exception as e:
            log.warning("falha na validação: %s", type(e).__name__)  # sem texto (RN-701)
            return _erro_interno(n.citacao)

    # --- RN-402 --------------------------------------------------------------------------------

    def _validar(self, n: CitacaoNormalizada, frase: str) -> Resultado:
        c = n.citacao
        if c.tipo is TipoCitacao.GENERICA:
            return Resultado(
                c, EstadoCitacao.REFERENCIA_GENERICA, explicacao=explicar(Motivo.GENERICA)
            )
        if n.diploma_id is None:
            return self._passo_1(n)
        if n.diploma_id in DIPLOMAS_REVOGADOS or (
            n.diploma_id in self.indice.diplomas and self.indice.diplomas[n.diploma_id].revogado
        ):  # passo 2
            return Resultado(
                c,
                DIVERGENTE,
                (TipoErro.T6,),
                explicacao=explicar(Motivo.DIPLOMA_REVOGADO, diploma=n.diploma_id),
            )
        if n.diploma_id not in self.indice.diplomas:  # v1.5: diploma ainda não ingerido
            return Resultado(
                c,
                FORA_DA_BASE,
                avisos=(Aviso.VERIFICACAO_INCOMPLETA,),
                explicacao=explicar(Motivo.FORA_NAO_INGERIDO, diploma=n.diploma_id),
            )
        if n.sufixo_encadeado:  # v1.6: dispositivo sem ID canônico (RN-302)
            return Resultado(
                c,
                FORA_DA_BASE,
                avisos=(Aviso.VERIFICACAO_INCOMPLETA,),
                explicacao=explicar(Motivo.FORA_SEM_ID),
            )
        if n.caminho is not None:  # v1.7: citação de estrutura fora do padrão (RN-105)
            citado_id = canonizar_id(f"{n.diploma_id}:{n.caminho}")
            if (
                citado_id in self.indice.estrutura_fora_do_padrao
                or segmentos_sem_ordem(citado_id) in self.indice.posicoes_na_fonte
            ):
                return Resultado(
                    c,
                    FORA_DA_BASE,
                    avisos=(Aviso.VERIFICACAO_INCOMPLETA,),
                    explicacao=explicar(Motivo.FORA_ESTRUTURA),
                )
        citado = normalizar_citado(c.texto_citado) if c.texto_citado else ""
        if n.romano_invalido:  # RN-304
            return self._divergente(
                n, (TipoErro.T2,), Motivo.ROMANO_INVALIDO, citado, frase, dispositivo_id=None
            )
        if n.dispositivo_ilegivel or n.caminho is None:  # RN-503
            return Resultado(c, DIVERGENTE, explicacao=explicar(Motivo.ILEGIVEL))
        dispositivo_id = canonizar_id(f"{n.diploma_id}:{n.caminho}")
        if dispositivo_id not in self.indice.dispositivos:
            return self._passo_3(n, citado, frase)
        duas = self._duas_leituras(n, dispositivo_id, citado)
        if duas is not None:
            return duas
        nao_vigente = self.indice.primeiro_nao_vigente(dispositivo_id)
        if nao_vigente is not None:  # passo 4
            return Resultado(
                c,
                DIVERGENTE,
                (TipoErro.T6,),
                dispositivo_id=dispositivo_id,
                explicacao=explicar(Motivo.T6, revogado_por=nao_vigente.revogado_por),
            )
        if citado:
            return self._passo_5(n, dispositivo_id, citado, frase)
        return Resultado(  # passo 6
            c, CONFERIDA, dispositivo_id=dispositivo_id, explicacao=explicar(Motivo.CONFERIDA)
        )

    def _passo_1(self, n: CitacaoNormalizada) -> Resultado:
        """RN-402, passo 1: o diploma não foi resolvido."""
        c = n.citacao
        if n.norma is not None and n.norma.ano is not None:
            norma = _escrever_norma(n.norma)
            existe = self.consulta.existe(n.norma.tipo, n.norma.numero, n.norma.ano)
            if existe is True:  # 1a
                return Resultado(
                    c, FORA_DA_BASE, explicacao=explicar(Motivo.FORA_NORMA, norma=norma)
                )
            if existe is False:  # 1b
                return Resultado(
                    c, DIVERGENTE, (TipoErro.T1,), explicacao=explicar(Motivo.T1, norma=norma)
                )
            return Resultado(  # 1c
                c,
                FORA_DA_BASE,
                avisos=(Aviso.VERIFICACAO_INCOMPLETA,),
                explicacao=explicar(Motivo.FORA_LEXML_INDISPONIVEL, norma=norma),
            )
        if n.apelido_desconhecido:  # 1d
            return Resultado(c, FORA_DA_BASE, explicacao=explicar(Motivo.FORA_APELIDO))
        candidatos = self._candidatos_t9(n)  # 1e
        return Resultado(
            c,
            DIVERGENTE,
            (TipoErro.T9,),
            candidatos=candidatos,
            explicacao=explicar(Motivo.T9, candidatos=bool(candidatos)),
        )

    def _t7(self, c: Citacao, alternativa: str, escrito_existe: bool = False) -> Resultado:
        """RN-402, passo 3a (v1.5): T7 para a leitura no nível correto. v1.7: leitura listada
        como de estrutura fora do padrão (RN-105) não corrige."""
        novo = escrever_id(alternativa)
        if alternativa in self.indice.estrutura_fora_do_padrao:
            return Resultado(
                c,
                DIVERGENTE,
                (TipoErro.T7,),
                candidatos=(alternativa,),
                explicacao=explicar(
                    Motivo.T7_ESTRUTURA_DUAS if escrito_existe else Motivo.T7_ESTRUTURA, novo=novo
                ),
            )
        if self.indice.vigente_na_linha(alternativa):
            return Resultado(
                c,
                CORRIGIDA,
                (TipoErro.T7,),
                dispositivo_id=alternativa,
                correcao=Correcao(c.trecho, novo, TipoErro.T7, alternativa),
                explicacao=explicar(Motivo.T7, novo=novo),
            )
        return Resultado(
            c,
            DIVERGENTE,
            (TipoErro.T7, TipoErro.T6),
            candidatos=(alternativa,),
            explicacao=explicar(Motivo.T7_REVOGADO, novo=novo),
        )

    def _duas_leituras(
        self, n: CitacaoNormalizada, dispositivo_id: str, citado: str
    ) -> Resultado | None:
        """RN-402 v1.5, hierarquia impossível com as duas leituras na base (antes do passo 4).
        None: segue os passos 4 a 6 com o dispositivo escrito."""
        alternativa = self._leitura_alternativa(n)
        if alternativa is None:
            return None
        c = n.citacao
        if c.texto_citado:
            bate_alternativa = (
                bool(citado) and self.indice.achar_em(alternativa, citado) is not None
            )
            bate_escrito = bool(citado) and self.indice.achar_em(dispositivo_id, citado) is not None
            if bate_alternativa and not bate_escrito:
                return self._t7(c, alternativa, escrito_existe=True)
            if bate_escrito and not bate_alternativa:
                return None
        return Resultado(
            c,
            DIVERGENTE,
            (TipoErro.T7,),
            candidatos=(dispositivo_id, alternativa)[: self.config.max_candidatos],
            explicacao=explicar(Motivo.T7_AMBIGUO, novo=escrever_id(alternativa)),
        )

    def _passo_3(self, n: CitacaoNormalizada, citado: str, frase: str) -> Resultado:
        """RN-402, passo 3: o dispositivo não existe no diploma."""
        c = n.citacao
        alternativa = self._leitura_alternativa(n)
        if alternativa is not None and (
            not c.texto_citado or (citado and self.indice.achar_em(alternativa, citado) is not None)
        ):  # 3a
            return self._t7(c, alternativa)
        preferidos: tuple[str, ...] = ()
        if self._busca_outro(citado):
            achados = self.indice.achar(citado)
            vigentes = self._vigentes(achados)
            if len(vigentes) == 1:  # 3b (RN-406: exatamente um)
                return self._corrigir_por_texto(n, vigentes[0], citado)
            de_revogado = [a for a in achados if self.indice.diploma_revogado(a)]
            if not vigentes and achados and len(de_revogado) == len(achados):  # 3c
                diploma = self.indice.dispositivos[de_revogado[0]].diploma_id
                return Resultado(
                    c,
                    DIVERGENTE,
                    (TipoErro.T4, TipoErro.T6),
                    candidatos=tuple(de_revogado[: self.config.max_candidatos]),
                    explicacao=explicar(Motivo.T4_DIPLOMA_REVOGADO, diploma=diploma),
                )
            preferidos = tuple(vigentes)
        return self._divergente(  # 3d
            n,
            (TipoErro.T2,),
            Motivo.T2,
            citado,
            frase,
            dispositivo_id=None,
            preferidos=preferidos,
        )

    def _passo_5(
        self, n: CitacaoNormalizada, dispositivo_id: str, citado: str, frase: str
    ) -> Resultado:
        """RN-402, passo 5: o dispositivo existe, está vigente e há texto citado."""
        c = n.citacao
        trecho_id = self.indice.achar_em(dispositivo_id, citado)
        if trecho_id is not None:  # 5a (nunca CORRIGIDA)
            return Resultado(
                c,
                CONFERIDA,
                dispositivo_id=dispositivo_id,
                dispositivo_trecho_id=trecho_id,
                explicacao=explicar(Motivo.CONFERIDA_TEXTO),
            )
        preferidos: tuple[str, ...] = ()
        if self._busca_outro(citado):
            outros = [
                a
                for a in self.indice.achar(citado)
                if a != dispositivo_id and not self.indice.descende_de(a, dispositivo_id)
            ]
            vigentes = self._vigentes(outros)
            if len(vigentes) == 1:  # 5b
                return self._corrigir_por_texto(n, vigentes[0], citado)
            preferidos = tuple(vigentes)
            if not outros:  # 5c: nenhum outro dispositivo bate
                oficial = self.indice.texto_integral(dispositivo_id)
                s = similaridade(citado, oficial)
                if s.razao >= self.config.limiar_similaridade_t5 and self.indice.em_um_texto(
                    dispositivo_id, oficial[s.inicio : s.fim]
                ):  # RN-503: o novo tem de ser texto oficial de um só dispositivo
                    alterado_por = self.indice.dispositivos[dispositivo_id].alterado_por
                    erros = (TipoErro.T5, TipoErro.T6) if alterado_por else (TipoErro.T5,)
                    avisos = (Aviso.REDACAO_ALTERADA,) if alterado_por else ()
                    original = c.texto_citado or ""
                    return Resultado(
                        c,
                        CORRIGIDA,
                        erros,
                        dispositivo_id=dispositivo_id,
                        dispositivo_trecho_id=dispositivo_id,
                        correcao=Correcao(
                            original, oficial[s.inicio : s.fim], TipoErro.T5, dispositivo_id
                        ),
                        avisos=avisos,
                        explicacao=explicar(Motivo.T5, alterado_por=alterado_por),
                    )
        return self._divergente(  # 5d
            n,
            (TipoErro.T5,),
            Motivo.T5_DIVERGENTE,
            citado,
            frase,
            dispositivo_id=dispositivo_id,
            preferidos=preferidos,
        )

    # --- Apoio ---------------------------------------------------------------------------------

    def _busca_outro(self, citado: str) -> bool:
        """RN-404: texto citado curto não procura outro dispositivo (passos 3b e 5b) nem corrige
        o texto (5c, v1.5)."""
        return bool(citado) and contar_palavras(citado) >= self.config.min_palavras_texto_citado

    def _vigentes(self, achados: list[str]) -> list[str]:
        """RN-406: dispositivos vigentes (na linha), fora de diploma revogado."""
        return [
            a
            for a in achados
            if self.indice.vigente_na_linha(a) and not self.indice.diploma_revogado(a)
        ]

    def _leitura_alternativa(self, n: CitacaoNormalizada) -> str | None:
        """RN-402, passo 3a: a leitura no nível correto (RN-305), se existe e é única.

        "§ I" num artigo com parágrafo único não é única: pode ser o parágrafo único.
        """
        if not n.hierarquia_impossivel or n.leitura_alternativa_id is None:
            return None
        alternativa = canonizar_id(n.leitura_alternativa_id)
        if alternativa not in self.indice.dispositivos:
            return None
        escrito = canonizar_id(n.dispositivo_id or "")
        pai, _, ultimo = escrito.rpartition(".")
        if ultimo == "par1" and f"{pai}.parunico" in self.indice.dispositivos:
            return None
        return alternativa

    def _corrigir_por_texto(self, n: CitacaoNormalizada, achado: str, citado: str) -> Resultado:
        """RN-402, passos 3b e 5b, com o bloqueio por bloco de alteração (v1.4) e por estrutura
        fora do padrão (v1.6 e v1.7)."""
        c = n.citacao
        erro = (
            TipoErro.T3
            if self.indice.dispositivos[achado].diploma_id == n.diploma_id
            else TipoErro.T4
        )
        novo = escrever_id(achado)
        blocos = self.indice.blocos_com(citado)
        if blocos:
            candidatos = _sem_repetir([achado, *(b.dispositivo_id for b in blocos)])
            return Resultado(
                c,
                DIVERGENTE,
                (erro,),
                candidatos=tuple(candidatos[: self.config.max_candidatos]),
                explicacao=explicar(Motivo.BLOQUEIO_BLOCO, novo=novo),
            )
        if (
            achado in self.indice.estrutura_fora_do_padrao
            or achado in self.indice.ancestrais_de_estrutura
        ):  # v1.7: também o achado com descendente listado
            return Resultado(
                c,
                DIVERGENTE,
                (erro,),
                candidatos=(achado,),
                explicacao=explicar(Motivo.BLOQUEIO_ESTRUTURA, novo=novo),
            )
        motivo = Motivo.T3 if erro is TipoErro.T3 else Motivo.T4
        return Resultado(
            c,
            CORRIGIDA,
            (erro,),
            dispositivo_id=achado,
            dispositivo_trecho_id=achado,
            correcao=Correcao(c.trecho, novo, erro, achado),
            explicacao=explicar(motivo, novo=novo),
        )

    def _divergente(
        self,
        n: CitacaoNormalizada,
        erros: tuple[TipoErro, ...],
        motivo: Motivo,
        citado: str,
        frase: str,
        *,
        dispositivo_id: str | None,
        preferidos: tuple[str, ...] = (),
    ) -> Resultado:
        candidatos = self._candidatos(n, citado, frase, dispositivo_id, preferidos)
        return Resultado(
            n.citacao,
            DIVERGENTE,
            erros,
            dispositivo_id=dispositivo_id,
            candidatos=candidatos,
            explicacao=explicar(motivo, candidatos=bool(candidatos)),
        )

    def _candidatos(
        self,
        n: CitacaoNormalizada,
        citado: str,
        frase: str,
        dispositivo_id: str | None,
        preferidos: tuple[str, ...],
    ) -> tuple[str, ...]:
        """RN-405: maior similaridade com o texto citado; busca lexical e semântica da frase da
        afirmação no mesmo diploma; artigos vizinhos. Um candidato nunca vira correção."""
        lista: list[str] = list(preferidos)
        if citado and self._busca_outro(citado):
            lista += self.indice.parecidos(citado, self.config.limiar_similaridade_t5)
        if self.busca is not None and n.diploma_id is not None and frase.strip():
            lista += self._buscar(frase, n.diploma_id)
        if n.diploma_id is not None and n.caminho is not None:
            lista += self.indice.vizinhos(n.diploma_id, n.caminho)
        saida = [i for i in _sem_repetir(lista) if i != dispositivo_id]
        return tuple(saida[: self.config.max_candidatos])

    def _buscar(self, frase: str, diploma_id: str) -> list[str]:
        """RN-405. Falha da busca só tira os candidatos dela (o estado já é DIVERGENTE)."""
        assert self.busca is not None
        try:
            achados = self.busca.buscar(frase, diploma_id)
        except Exception as e:
            log.warning("busca de candidatos falhou: %s", type(e).__name__)  # sem texto (RN-701)
            return []
        return [
            a
            for a in achados
            if a in self.indice.dispositivos
            and self.indice.dispositivos[a].diploma_id == diploma_id
        ]

    def _candidatos_t9(self, n: CitacaoNormalizada) -> tuple[str, ...]:
        """RN-402, passo 1e: o dispositivo citado em cada diploma possível da base."""
        if n.caminho is None:
            return ()
        diplomas = n.diplomas_possiveis or tuple(
            d for d in ORDEM_RN_101 if d in self.indice.diplomas
        )
        saida = []
        for d in diplomas:
            id_ = canonizar_id(f"{d}:{n.caminho}")
            if id_ in self.indice.dispositivos:
                saida.append(id_)
        return tuple(saida[: self.config.max_candidatos])

    def _aviso_recente(self, r: Resultado) -> Resultado:
        """RN-402, passo 7: ALTERACAO_RECENTE, contado a partir da data da base (RN-401)."""
        if r.estado not in (CONFERIDA, CORRIGIDA) or r.dispositivo_id is None:
            return r
        d = self.indice.dispositivos.get(r.dispositivo_id)
        base = self.indice.data_base
        if d is None or d.data_ultima_alteracao is None or base is None:
            return r
        if (base - d.data_ultima_alteracao).days > self.config.dias_alteracao_recente:
            return r
        dias = self.config.dias_alteracao_recente
        return replace(
            r,
            avisos=(*r.avisos, Aviso.ALTERACAO_RECENTE),
            explicacao=_juntar(r.explicacao, f" Alterado nos últimos {dias} dias."),
        )


ORDEM_RN_101 = ("CF", "CC", "CPC", "CP", "CPP", "CLT", "CDC", "CTN", "ECA", "LGPD")


def _sem_correcao_do_llm(r: Resultado, max_candidatos: int) -> Resultado:
    """RN-503 (decisão do usuário, etapa 7): o dispositivo de uma citação extraída por LLM foi
    escrito pelo próprio LLM. Ela nunca vira CORRIGIDA: fica DIVERGENTE, com o alvo da correção
    como candidato e os mesmos tipos de erro."""
    assert r.correcao is not None
    alvo = r.correcao.dispositivo_id
    return replace(
        r,
        estado=DIVERGENTE,
        dispositivo_id=None,
        dispositivo_trecho_id=None,
        correcao=None,
        candidatos=(alvo,)[:max_candidatos],
        avisos=tuple(a for a in r.avisos if a is not Aviso.ALTERACAO_RECENTE),
        explicacao=explicar(Motivo.CORRECAO_LLM, novo=escrever_id(alvo)),
    )


def frase_da_afirmacao(texto: str, c: Citacao) -> str:
    """RN-405: a frase do texto que contém a citação, sem o trecho da citação."""
    for ini, fim in paragrafos(texto):
        if not ini <= c.inicio < fim:
            continue
        for a, b in frases(texto, ini, fim, regioes_entre_aspas(texto, ini, fim)):
            if a <= c.inicio < b:
                return texto[a : c.inicio] + texto[min(c.fim, b) : b]
    return ""


def _sem_repetir(ids: list[str]) -> list[str]:
    return list(dict.fromkeys(ids))


def _juntar(explicacao: str, complemento: str) -> str:
    texto = explicacao + complemento
    return texto if len(texto) <= LIMITE else texto[: LIMITE - 1].rstrip() + "…"


_NOMES_TIPO = {
    TipoDiploma.LEI: "Lei",
    TipoDiploma.LEI_COMPLEMENTAR: "Lei Complementar",
    TipoDiploma.DECRETO_LEI: "Decreto-Lei",
    TipoDiploma.CONSTITUICAO: "Constituição",
}


def _escrever_norma(norma: NormaEscrita) -> str:
    numero = f"{norma.numero:,}".replace(",", ".")
    ano = f"/{norma.ano}" if norma.ano else ""
    return f"{_NOMES_TIPO[norma.tipo]} nº {numero}{ano}"


def _erro_interno(c: Citacao) -> Resultado:
    return Resultado(c, DIVERGENTE, explicacao=explicar(Motivo.ERRO_INTERNO))


def _sem_correcao_em_trecho_compartilhado(
    resultados: list[Resultado], max_candidatos: int
) -> list[Resultado]:
    """RN-503 e RN-505: itens de uma lista ou intervalo expandido (RN-403) dividem o mesmo
    trecho. Trocar o trecho pelo `novo` de um item apagaria os outros; na dúvida, DIVERGENTE,
    com o alvo da correção como candidato."""
    por_trecho = Counter((r.citacao.inicio, r.citacao.fim) for r in resultados)
    saida = []
    for r in resultados:
        if (
            r.correcao is not None
            and r.correcao.original == r.citacao.trecho
            and por_trecho[(r.citacao.inicio, r.citacao.fim)] > 1
        ):
            novo = r.correcao.novo
            r = replace(
                r,
                estado=DIVERGENTE,
                dispositivo_id=None,
                dispositivo_trecho_id=None,
                correcao=None,
                candidatos=(r.correcao.dispositivo_id,)[:max_candidatos],
                avisos=tuple(a for a in r.avisos if a is not Aviso.ALTERACAO_RECENTE),
                explicacao=explicar(Motivo.CORRECAO_EM_LISTA, novo=novo),
            )
        saida.append(r)
    return saida
