"""RN-201: LLM extraction of the citations the rules did not recognize, sentence by sentence.

The LLM only points at spans of the sentence; `citations.extraction` checks each one against the
text and drops the sentence if anything does not match (RN-208).
"""

from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, StrictStr

from ipsis.citations.extraction import LLMCitation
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


# The JSON keys are part of the prompt, in Portuguese; the aliases read them.
class _Item(BaseModel):
    model_config = ConfigDict(extra="forbid")
    span: StrictStr = Field(alias="trecho")
    written_statute: StrictStr | None = Field(alias="diploma_escrito")
    written_provision: StrictStr | None = Field(alias="dispositivo_escrito")
    quoted_text: StrictStr | None = Field(alias="texto_citado")


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")
    citations: list[_Item] = Field(alias="citacoes")


class LLMExtractor:
    """`LLMCitationExtractor` (RN-201). An answer outside the format raises: the extraction drops
    the sentence and counts the failure (RN-208)."""

    def __init__(self, model: TextModel) -> None:
        self.model = model

    def extract(self, span: str) -> Sequence[LLMCitation]:
        """`LLMCitationExtractor.extract`."""
        raw = self.model.generate_json(SYSTEM, span, SCHEMA)
        response = _Response.model_validate(raw)
        return [
            LLMCitation(i.span, i.written_statute, i.written_provision, i.quoted_text)
            for i in response.citations
        ]
