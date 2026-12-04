"""RN-701: user text never reaches a log. The one way the code logs a failure."""

import logging


def log_failure(
    logger: logging.Logger, what: str, exc: BaseException, *, level: int = logging.WARNING
) -> None:
    """Logs `what` and the exception's type only. The message, `str(exc)` and the traceback can
    carry the user's text, so they are never logged."""
    logger.log(level, "%s: %s", what, type(exc).__name__)
