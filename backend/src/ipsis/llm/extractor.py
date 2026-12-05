"""RN-201: LLM extraction of the citations the rules did not recognize, sentence by sentence.

The LLM only points at spans of the sentence; `citations.extracao` checks each one against the
text and drops the sentence if anything does not match (RN-208).
"""

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictStr

from ipsis.citations.extracao import CitacaoLLM
from ipsis.llm.client import TextModel

SYSTEM = """\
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

_TEXT_OR_NULL = {"type": ["string", "null"]}
SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "citacoes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "trecho": {"type": "string"},
                    "diploma_escrito": _TEXT_OR_NULL,
                    "dispositivo_escrito": _TEXT_OR_NULL,
                    "texto_citado": _TEXT_OR_NULL,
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


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")
    citacoes: list[_Item]


class LLMExtractor:
    """`ExtratorLLM` (RN-201). An answer outside the format raises: the extraction drops the
    sentence and counts the failure (RN-208)."""

    def __init__(self, model: TextModel) -> None:
        self.model = model

    def extrair(self, trecho: str) -> Sequence[CitacaoLLM]:
        """`ExtratorLLM.extrair`; the method name follows the protocol in `citations`."""
        raw = self.model.generate_json(SYSTEM, trecho, SCHEMA)
        response = _Response.model_validate(raw)
        return [
            CitacaoLLM(i.trecho, i.diploma_escrito, i.dispositivo_escrito, i.texto_citado)
            for i in response.citacoes
        ]
