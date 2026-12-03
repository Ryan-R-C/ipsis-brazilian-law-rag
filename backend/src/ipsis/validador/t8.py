"""RN-408: T8 experimental, depois da validação.

Com `T8_EXPERIMENTAL` ativo, cada citação CONFERIDA vai a um juiz (injetado; o LLM fica em
`llm/`), com a frase da afirmação e o texto integral do dispositivo na base. O veredito vai só
para `experimental_t8`: o estado, os erros, a explicação e o texto corrigido não mudam (RN-401),
e a API não expõe o campo (MVP).
"""

import logging
from dataclasses import replace
from typing import Any, Protocol

from ipsis.config import Config
from ipsis.dominio import EstadoCitacao
from ipsis.validador.aplicacao import TextoVerificado
from ipsis.validador.indice import IndiceBase
from ipsis.validador.validador import frase_da_afirmacao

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
    """RN-408. `texto` é o texto validado (as posições das citações são dele). Uma falha do juiz
    fica registrada em `experimental_t8` e não bloqueia nada."""
    if not config.t8_experimental or juiz is None:
        return verificado
    resultados = []
    for r in verificado.resultados:
        if r.estado is not EstadoCitacao.CONFERIDA or r.dispositivo_id is None:
            resultados.append(r)
            continue
        afirmacao = frase_da_afirmacao(texto, r.citacao).strip()
        if not any(ch.isalnum() for ch in afirmacao):  # sem afirmação, não há o que julgar
            resultados.append(r)
            continue
        try:
            t8 = juiz.julgar(
                afirmacao,
                r.dispositivo_id,
                indice.texto_integral(r.dispositivo_id),
            )
        except Exception as e:
            log.warning("juiz T8 falhou: %s", type(e).__name__)  # sem texto (RN-701)
            t8 = {"veredito": None, "falha": type(e).__name__}
        resultados.append(replace(r, experimental_t8=t8))
    return replace(verificado, resultados=tuple(resultados))
