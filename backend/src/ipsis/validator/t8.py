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
from ipsis.domain import CitationState
from ipsis.privacy import log_failure
from ipsis.validator.corrections import CheckedText
from ipsis.validator.index import BaseIndex
from ipsis.validator.validation import claim_sentence

log = logging.getLogger(__name__)


class T8Judge(Protocol):
    def judge(self, claim: str, provision_id: str, official_text: str) -> dict[str, Any]: ...


def apply_t8(
    text: str,
    checked: CheckedText,
    index: BaseIndex,
    judge: T8Judge | None,
    config: Config,
) -> CheckedText:
    """RN-408. `text` is the validated text (the citation positions refer to it). A judge
    failure is recorded in `experimental_t8` and blocks nothing."""
    if not config.t8_experimental or judge is None:
        return checked
    results = []
    for r in checked.results:
        if r.state is not CitationState.CONFERIDA or r.provision_id is None:
            results.append(r)
            continue
        claim = claim_sentence(text, r.citation).strip()
        if not any(ch.isalnum() for ch in claim):  # no claim, nothing to judge
            results.append(r)
            continue
        try:
            t8 = judge.judge(
                claim,
                r.provision_id,
                index.full_text(r.provision_id),
            )
        except Exception as e:
            log_failure(log, "T8 judge failed", e)  # RN-701
            t8 = {"veredito": None, "falha": type(e).__name__}
        results.append(replace(r, experimental_t8=t8))
    return replace(checked, results=tuple(results))
