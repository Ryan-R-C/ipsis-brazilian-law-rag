"""What the API routes share: the validator, the settings, the usage limits and the LLM pieces.

`ApiContext` is re-exported by `ipsis.api.main`, where the composition root and the tests import
it from.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from ipsis.api.cost import CostControl
from ipsis.api.limits import PerIPLimit
from ipsis.api.report_store import ReportStore
from ipsis.citations.extraction import LLMCitationExtractor
from ipsis.clock import today_in_brazil
from ipsis.environment import Environment
from ipsis.rag.assistant import Assistant
from ipsis.validator.validation import Validator


@dataclass(slots=True)
class ApiContext:
    validator: Validator
    environment: Environment
    limit: PerIPLimit
    reports: ReportStore
    today: Callable[[], date] = today_in_brazil
    report_limit: PerIPLimit | None = None
    assistant: Assistant | None = None  # Perguntar mode
    cost: CostControl | None = None  # RN-706
    extractor: LLMCitationExtractor | None = None  # RN-201, in Verificar texto

    def llm_available(self) -> bool:
        """RN-706: with no ceiling set, or with the ceiling reached, no LLM."""
        return self.cost is not None and self.cost.available()


def ask_available(ctx: ApiContext) -> bool:
    """RN-706: the Perguntar mode needs the assistant and the LLM within the ceiling."""
    return ctx.assistant is not None and ctx.llm_available()
