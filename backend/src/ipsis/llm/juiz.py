"""RN-408: juiz T8 experimental. Diz se o texto oficial do dispositivo sustenta a afirmação.

O veredito vai só para `experimental_t8` e para a avaliação; nunca decide o estado (RN-401).
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, StrictStr, ValidationError

from ipsis.citations.escrita import escrever_id
from ipsis.llm.cliente import ModeloDeTexto

SISTEMA = """\
Você avalia se um dispositivo de lei brasileira sustenta uma afirmação. Use só o texto oficial \
recebido; não use conhecimento próprio sobre a lei.

Responda:
- SUSTENTA, se o texto oficial diz o que a afirmação atribui a ele;
- NAO_SUSTENTA, se o texto oficial não diz isso ou diz outra coisa;
- INCERTO, se a afirmação for vaga demais para decidir.

Dê também uma justificativa curta, em português, com até duas frases."""

PEDIDO = """\
Afirmação: {afirmacao}

Dispositivo citado: {dispositivo}

Texto oficial do dispositivo:
{texto_oficial}"""

Veredito = Literal["SUSTENTA", "NAO_SUSTENTA", "INCERTO"]

ESQUEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "veredito": {"type": "string", "enum": ["SUSTENTA", "NAO_SUSTENTA", "INCERTO"]},
        "justificativa": {"type": "string"},
    },
    "required": ["veredito", "justificativa"],
    "additionalProperties": False,
}


class _Resposta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    veredito: Veredito
    justificativa: StrictStr


class JuizPorLLM:
    """`JuizT8` (RN-408) sobre o `ModeloDeTexto`. Resposta fora do formato levanta ValueError."""

    def __init__(self, modelo: ModeloDeTexto) -> None:
        self.modelo = modelo

    def julgar(self, afirmacao: str, dispositivo_id: str, texto_oficial: str) -> dict[str, Any]:
        pedido = PEDIDO.format(
            afirmacao=afirmacao,
            dispositivo=escrever_id(dispositivo_id),
            texto_oficial=texto_oficial,
        )
        bruto = self.modelo.gerar_json(SISTEMA, pedido, ESQUEMA)
        try:
            r = _Resposta.model_validate(bruto)
        except ValidationError as e:
            raise ValueError("resposta do juiz fora do formato") from e
        return {"veredito": r.veredito, "justificativa": r.justificativa}
