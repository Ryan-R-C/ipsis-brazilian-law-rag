"""GET /api/base: the base's date, statutes, state labels and notices."""

from fastapi import APIRouter

from ipsis.api import schemas as e
from ipsis.api.context import ApiContext, ask_available
from ipsis.api.texts import ASK_DISABLED, PRIVACY_NOTICE, RESULTS_NOTICE, STATE_LABELS


def build_router(ctx: ApiContext) -> APIRouter:
    router = APIRouter()
    index = ctx.validator.index
    config = ctx.validator.config

    @router.get(
        "/api/base",
        operation_id="base_api_base_get",
        summary="Base",
    )
    def base() -> e.BaseResponse:
        """RN-109, RN-601, RN-603, RN-604, RN-702."""
        return e.BaseResponse(
            base_date=index.base_date,
            statutes=[
                e.StatuteInfo(id=s.id, name=s.name, url=s.url, collected_on=s.collected_on)
                for s in index.statutes.values()
            ],
            states=[e.LabeledState(state=k, label=v) for k, v in STATE_LABELS.items()],
            results_notice=RESULTS_NOTICE,
            privacy_notice=PRIVACY_NOTICE.format(provider=ctx.environment.llm_provider),
            max_characters=config.max_input_characters,
            ask_available=ask_available(ctx),
            llm_extraction=ctx.extractor is not None and ctx.llm_available(),
            llm_notice=None if ask_available(ctx) else ASK_DISABLED,
        )

    return router
