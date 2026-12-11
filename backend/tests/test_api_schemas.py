"""The API schemas have English fields and keep the Portuguese JSON keys (the API contract)."""

import pytest
from pydantic import BaseModel, ValidationError

from ipsis.api import schemas as s

REQUESTS: list[type[BaseModel]] = [s.VerifyRequest, s.AskRequest, s.ReportRequest]
RESPONSES: list[type[BaseModel]] = [
    s.StatuteInfo,
    s.LabeledState,
    s.BaseResponse,
    s.DetailLine,
    s.ProvisionDetail,
    s.Named,
    s.CorrectionOut,
    s.CitationOut,
    s.VerifyResponse,
]
# Fields whose JSON key is already their name.
SAME_NAME = {"id", "url", "status", "original"}


@pytest.mark.parametrize("model", REQUESTS + RESPONSES, ids=lambda m: m.__name__)
def test_rn602_every_renamed_field_has_its_json_key_as_alias(model: type[BaseModel]) -> None:
    for name, field in model.model_fields.items():
        assert field.alias is not None or name in SAME_NAME, f"{model.__name__}.{name}"


def test_rn704_requests_refuse_the_english_field_names() -> None:
    with pytest.raises(ValidationError):
        s.VerifyRequest.model_validate({"text": "x"})
    with pytest.raises(ValidationError):
        s.AskRequest.model_validate({"question": "x"})
    with pytest.raises(ValidationError):
        s.ReportRequest.model_validate(
            {"provision_id": "CC:art1", "state": "CONFERIDA", "errors": [], "action": "ACEITAR"}
        )
    assert s.VerifyRequest.model_validate({"texto": "x"}).text == "x"


def test_rn602_responses_are_written_with_the_json_keys() -> None:
    named = s.Named(code="T1", name="n")
    assert named.model_dump(by_alias=True) == {"codigo": "T1", "nome": "n"}
