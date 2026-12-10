"""RN-408: the experimental T8 judge. It says whether the provision's official text supports the
claim.

The verdict goes only to `experimental_t8` and to the evaluation; it never decides the state
(RN-401).
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, StrictStr, ValidationError

from ipsis.citations.writing import write_id
from ipsis.llm.client import TextModel

SYSTEM = """\
Você avalia se um dispositivo de lei brasileira sustenta uma afirmação. Use só o texto oficial \
recebido; não use conhecimento próprio sobre a lei.

Responda:
- SUSTENTA, se o texto oficial diz o que a afirmação atribui a ele;
- NAO_SUSTENTA, se o texto oficial não diz isso ou diz outra coisa;
- INCERTO, se a afirmação for vaga demais para decidir.

Dê também uma justificativa curta, em português, com até duas frases."""

REQUEST = """\
Afirmação: {afirmacao}

Dispositivo citado: {dispositivo}

Texto oficial do dispositivo:
{texto_oficial}"""

Verdict = Literal["SUSTENTA", "NAO_SUSTENTA", "INCERTO"]

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "veredito": {"type": "string", "enum": ["SUSTENTA", "NAO_SUSTENTA", "INCERTO"]},
        "justificativa": {"type": "string"},
    },
    "required": ["veredito", "justificativa"],
    "additionalProperties": False,
}


class _Response(BaseModel):
    model_config = ConfigDict(extra="forbid")
    veredito: Verdict
    justificativa: StrictStr


class LLMJudge:
    """`T8Judge` (RN-408) over the `TextModel`. An answer outside the format raises ValueError."""

    def __init__(self, model: TextModel) -> None:
        self.model = model

    def judge(self, claim: str, provision_id: str, official_text: str) -> dict[str, Any]:
        """`T8Judge.judge`, the protocol in `validator.t8`. The keys of the returned dict are
        evaluation data and stay as they are."""
        request = REQUEST.format(
            afirmacao=claim,
            dispositivo=write_id(provision_id),
            texto_oficial=official_text,
        )
        raw = self.model.generate_json(SYSTEM, request, SCHEMA)
        try:
            r = _Response.model_validate(raw)
        except ValidationError as e:
            raise ValueError("judge answer outside the format") from e
        return {"veredito": r.veredito, "justificativa": r.justificativa}
