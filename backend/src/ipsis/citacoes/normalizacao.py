"""Normalização de citações (RN-301 a RN-305)."""

from dataclasses import dataclass, replace
from datetime import date

from ipsis.citacoes.diplomas import NormaEscrita, resolver_diploma
from ipsis.citacoes.dispositivos import LeitorDeDispositivo, segmentos
from ipsis.citacoes.texto import dobrar
from ipsis.dominio import Citacao, TipoCitacao
from ipsis.ingestao.coleta import hoje_no_brasil

__all__ = ["CitacaoNormalizada", "NormaEscrita", "ler_dispositivo", "normalizar"]


@dataclass(frozen=True, slots=True)
class CitacaoNormalizada:
    """Citação com diploma resolvido e ID canônico. Tipo extra (a seção 4 é contrato mínimo):
    traz o que o validador precisa para os passos 1, 3a e o T2 de romano inválido (RN-402)."""

    citacao: Citacao
    diploma_id: str | None = None  # RN-301: resolvido pelo dicionário ou por tipo+número+ano
    norma: NormaEscrita | None = None  # escrita por número, sem diploma das RN-101/102
    apelido_desconhecido: bool = False  # RN-402, passo 1d
    diplomas_possiveis: tuple[str, ...] = ()  # RN-402, passo 1e
    caminho: str | None = None  # ID canônico sem o diploma (RN-303)
    caminho_alternativo: str | None = None  # leitura no nível correto (RN-305)
    hierarquia_impossivel: bool = False  # RN-305
    romano_invalido: bool = False  # RN-304: a citação recebe T2
    # Dispositivo escrito que não se lê como um dispositivo (ex.: vindo do LLM): na dúvida,
    # DIVERGENTE (RN-503). A extração por regra não produz esse caso.
    dispositivo_ilegivel: bool = False
    # RN-302 v1.6: sufixo encadeado ("art. 359-M-A"), sem ID na RN-303 (RN-402: FORA_DA_BASE).
    sufixo_encadeado: bool = False

    @property
    def dispositivo_id(self) -> str | None:
        if self.diploma_id is None or self.caminho is None:
            return None
        return f"{self.diploma_id}:{self.caminho}"

    @property
    def leitura_alternativa_id(self) -> str | None:
        if self.diploma_id is None or self.caminho_alternativo is None:
            return None
        return f"{self.diploma_id}:{self.caminho_alternativo}"


def ler_dispositivo(escrito: str) -> tuple[str | None, str | None, bool, bool, bool] | None:
    """Lê um `dispositivo_escrito` de um só dispositivo. Devolve (caminho, alternativo,
    hierarquia impossível, romano inválido, sufixo encadeado), ou None se não for um
    dispositivo reconhecível."""
    texto = escrito.strip()
    leitor = LeitorDeDispositivo(dobrar(texto), texto)
    cadeia = leitor.cadeia(0, len(texto))
    if cadeia is None or cadeia.fim != len(texto):
        return None
    caminhos = cadeia.caminhos(max_intervalo=1)
    if len(caminhos) != 1:
        return None
    s = segmentos(caminhos[0])
    return s.caminho, s.alternativo, s.hierarquia_impossivel, s.romano_invalido, s.sufixo_encadeado


def normalizar(citacao: Citacao, *, hoje: date | None = None) -> CitacaoNormalizada:
    """RN-301 a RN-305."""
    d = resolver_diploma(citacao.diploma_escrito, hoje or hoje_no_brasil())
    base = CitacaoNormalizada(
        citacao,
        diploma_id=d.diploma_id,
        norma=d.norma,
        apelido_desconhecido=d.apelido_desconhecido,
        diplomas_possiveis=d.diplomas_possiveis,
    )
    if citacao.tipo is TipoCitacao.GENERICA or citacao.dispositivo_escrito is None:
        return base
    lido = ler_dispositivo(citacao.dispositivo_escrito)
    if lido is None:
        return replace(base, dispositivo_ilegivel=True)
    caminho, alternativo, impossivel, invalido, encadeado = lido
    return replace(
        base,
        caminho=caminho,
        caminho_alternativo=alternativo,
        hierarquia_impossivel=impossivel,
        romano_invalido=invalido,
        sufixo_encadeado=encadeado,
    )
