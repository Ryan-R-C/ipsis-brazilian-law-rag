"""What the API routes share: the validator, the settings, the usage limits and the LLM pieces.

`Contexto` keeps its Portuguese name and is re-exported by `ipsis.api.main`, where the
composition root and the tests import it from.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from ipsis.api.cost import ControleDeCusto
from ipsis.api.limits import LimitePorIP
from ipsis.api.report_store import Reportes
from ipsis.citations.extraction import LLMCitationExtractor
from ipsis.clock import today_in_brazil
from ipsis.environment import Environment
from ipsis.rag.assistant import Assistant
from ipsis.validator.validation import Validator


@dataclass(slots=True)
class Contexto:
    validador: Validator
    ambiente: Environment
    limite: LimitePorIP
    reportes: Reportes
    hoje: Callable[[], date] = today_in_brazil
    limite_reportes: LimitePorIP | None = None
    assistente: Assistant | None = None  # Perguntar mode
    custo: ControleDeCusto | None = None  # RN-706
    extrator: LLMCitationExtractor | None = None  # RN-201, in Verificar texto

    def llm_disponivel(self) -> bool:
        """RN-706: with no ceiling set, or with the ceiling reached, no LLM."""
        return self.custo is not None and self.custo.disponivel()


def ask_available(ctx: Contexto) -> bool:
    """RN-706: the Perguntar mode needs the assistant and the LLM within the ceiling."""
    return ctx.assistente is not None and ctx.llm_disponivel()
