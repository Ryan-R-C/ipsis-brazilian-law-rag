"""RN-201: extração por LLM das citações que as regras não reconheceram, frase a frase.

O LLM só aponta trechos da frase; `citacoes.extracao` confere cada um contra o texto e ignora a
frase se algo não bater (RN-208).
"""

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictStr

from ipsis.citations.extracao import CitacaoLLM
from ipsis.llm.cliente import ModeloDeTexto

SISTEMA = """\
Você extrai citações de legislação brasileira de uma frase. Uma citação menciona um diploma \
(constituição, código, lei, decreto-lei), um dispositivo (artigo, parágrafo, inciso, alínea, \
item) ou os dois.

Para cada citação da frase, devolva:
- trecho: o pedaço exato da frase que faz a citação, copiado caractere por caractere;
- diploma_escrito: o nome ou número do diploma como aparece no trecho, ou null se não houver;
- dispositivo_escrito: o dispositivo em forma padrão, como "art. 5", "art. 5, § 2", \
"art. 5, inciso III" ou "art. 5, inciso III, alínea a", ou null se a citação for só ao diploma;
- texto_citado: o texto entre aspas atribuído à citação, copiado sem as aspas, ou null.

Não invente nada que não esteja na frase. Se não houver citação, devolva a lista vazia."""

_TEXTO_OU_NULO = {"type": ["string", "null"]}
ESQUEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "citacoes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "trecho": {"type": "string"},
                    "diploma_escrito": _TEXTO_OU_NULO,
                    "dispositivo_escrito": _TEXTO_OU_NULO,
                    "texto_citado": _TEXTO_OU_NULO,
                },
                "required": ["trecho", "diploma_escrito", "dispositivo_escrito", "texto_citado"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["citacoes"],
    "additionalProperties": False,
}


class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    trecho: StrictStr
    diploma_escrito: StrictStr | None
    dispositivo_escrito: StrictStr | None
    texto_citado: StrictStr | None


class _Resposta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    citacoes: list[_Item]


class ExtratorPorLLM:
    """`ExtratorLLM` (RN-201). Resposta fora do formato levanta erro: a extração ignora a frase e
    conta a falha (RN-208)."""

    def __init__(self, modelo: ModeloDeTexto) -> None:
        self.modelo = modelo

    def extrair(self, trecho: str) -> Sequence[CitacaoLLM]:
        bruto = self.modelo.gerar_json(SISTEMA, trecho, ESQUEMA)
        resposta = _Resposta.model_validate(bruto)
        return [
            CitacaoLLM(i.trecho, i.diploma_escrito, i.dispositivo_escrito, i.texto_citado)
            for i in resposta.citacoes
        ]
