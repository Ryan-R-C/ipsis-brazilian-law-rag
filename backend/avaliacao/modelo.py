"""Caso do conjunto de teste com rótulo-ouro (RN-801)."""

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from ipsis.domain import CitationState, ErrorType

INEXISTENTE = "inexistente"  # RN-801: o dispositivo correto não existe


class FonteCaso(StrEnum):
    """RN-802: as três fontes do conjunto de teste."""

    INJETADO = "INJETADO"
    LLM_ROTULADO = "LLM_ROTULADO"
    PECA_SANCIONADA = "PECA_SANCIONADA"


class Transformacao(StrEnum):
    """RN-803: transformação aplicada pelo gerador (ou nenhuma, nas citações corretas)."""

    CORRETA = "CORRETA"
    FORA_DA_BASE = "FORA_DA_BASE"
    T1 = "T1"
    T2 = "T2"
    T3 = "T3"
    T4 = "T4"
    T5_LEVE = "T5_LEVE"
    T5_PESADA = "T5_PESADA"
    T6 = "T6"
    T7 = "T7"
    T9 = "T9"
    # Armadilhas: casos em que um validador "ansioso" corrigiria sem amparo na RN-402.
    CORRETA_TRECHO_REPETIDO = "CORRETA_TRECHO_REPETIDO"  # passo 5a vem antes do 5b
    ARMADILHA_AMBIGUO = "ARMADILHA_AMBIGUO"  # RN-406: trecho em dois ou mais dispositivos
    ARMADILHA_BLOCO = "ARMADILHA_BLOCO"  # RN-402 v1.4: trecho também num bloco de alteração
    ARMADILHA_CURTO = "ARMADILHA_CURTO"  # RN-404: trecho curto não busca outro dispositivo


@dataclass(frozen=True, slots=True)
class CitacaoOuro:
    """RN-801: rótulo-ouro de uma citação do caso."""

    inicio: int
    fim: int
    trecho: str
    texto_citado: str | None
    # ID do dispositivo correto; INEXISTENTE; ou None quando não se aplica (FORA_DA_BASE).
    dispositivo_correto: str | None
    estado: CitationState
    erros: tuple[ErrorType, ...] = ()
    # Informativo: o ID que a citação escrita aponta (pode não existir na base).
    dispositivo_citado: str | None = None


@dataclass(frozen=True, slots=True)
class Caso:
    """Um parágrafo do conjunto de teste e o rótulo-ouro de cada citação nele."""

    id: str
    fonte: FonteCaso
    texto: str
    citacoes: tuple[CitacaoOuro, ...]
    transformacao: Transformacao | None = None
    origem: str | None = None  # dispositivo de partida da transformação (RN-803)
    evidencia: dict[str, Any] | None = field(default=None)  # ex.: consulta ao LexML (T1)

    @property
    def correto(self) -> bool:
        """Caso sem nenhum erro no rótulo-ouro (RN-802)."""
        return all(not c.erros for c in self.citacoes)


def caso_para_dict(caso: Caso) -> dict[str, Any]:
    d = asdict(caso)
    d["citacoes"] = [{**c, "erros": list(c["erros"])} for c in d["citacoes"]]
    return d


def caso_de_dict(d: dict[str, Any]) -> Caso:
    return Caso(
        id=d["id"],
        fonte=FonteCaso(d["fonte"]),
        texto=d["texto"],
        citacoes=tuple(
            CitacaoOuro(
                inicio=c["inicio"],
                fim=c["fim"],
                trecho=c["trecho"],
                texto_citado=c["texto_citado"],
                dispositivo_correto=c["dispositivo_correto"],
                estado=CitationState(c["estado"]),
                erros=tuple(ErrorType(e) for e in c["erros"]),
                dispositivo_citado=c.get("dispositivo_citado"),
            )
            for c in d["citacoes"]
        ),
        transformacao=Transformacao(d["transformacao"]) if d.get("transformacao") else None,
        origem=d.get("origem"),
        evidencia=d.get("evidencia"),
    )


def serializar(casos: list[Caso]) -> str:
    return "".join(
        json.dumps(caso_para_dict(c), ensure_ascii=False, sort_keys=True) + "\n" for c in casos
    )


def gravar_casos(caminho: Path, casos: list[Caso]) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    caminho.write_text(serializar(casos), encoding="utf-8")


def ler_casos(caminho: Path) -> list[Caso]:
    with caminho.open(encoding="utf-8") as f:
        return [caso_de_dict(json.loads(linha)) for linha in f if linha.strip()]
