"""RN-408: experimental T8, after validation.

With `T8_EXPERIMENTAL` on, each CONFERIDA citation goes to a judge (injected; the LLM lives in
`llm/`), with the claim's sentence and the provision's full text in the base. The verdict goes
only to `experimental_t8`: the state, the errors, the explanation and the corrected text do not
change (RN-401), and the API does not expose the field (MVP).
"""

import logging
from dataclasses import replace
from typing import Any, Protocol

from ipsis.config import Config
from ipsis.domain import EstadoCitacao
from ipsis.privacy import log_failure
from ipsis.validator.aplicacao import TextoVerificado
from ipsis.validator.indice import IndiceBase
from ipsis.validator.validador import frase_da_afirmacao

log = logging.getLogger(__name__)


class JuizT8(Protocol):
    def julgar(self, afirmacao: str, dispositivo_id: str, texto_oficial: str) -> dict[str, Any]: ...


def aplicar_t8(
    texto: str,
    verificado: TextoVerificado,
    indice: IndiceBase,
    juiz: JuizT8 | None,
    config: Config,
) -> TextoVerificado:
    """RN-408. `texto` is the validated text (the citation positions refer to it). A judge
    failure is recorded in `experimental_t8` and blocks nothing."""
    if not config.t8_experimental or juiz is None:
        return verificado
    results = []
    for r in verificado.resultados:
        if r.estado is not EstadoCitacao.CONFERIDA or r.dispositivo_id is None:
            results.append(r)
            continue
        claim = frase_da_afirmacao(texto, r.citacao).strip()
        if not any(ch.isalnum() for ch in claim):  # no claim, nothing to judge
            results.append(r)
            continue
        try:
            t8 = juiz.julgar(
                claim,
                r.dispositivo_id,
                indice.texto_integral(r.dispositivo_id),
            )
        except Exception as e:
            log_failure(log, "T8 judge failed", e)  # RN-701
            t8 = {"veredito": None, "falha": type(e).__name__}
        results.append(replace(r, experimental_t8=t8))
    return replace(verificado, resultados=tuple(results))
