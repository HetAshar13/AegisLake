import json
from io import BytesIO

import pytest

from aegis_agent import local_proposal as llm
from aegis_agent import sql_repair_demo as repair


@pytest.mark.parametrize("text", ["amount_minor * 100", "select case_id from payments", "amount_minor; select 1", ""])
def test_untrusted_output_is_rejected(text):
    with pytest.raises(ValueError):
        llm.projection(text)


def test_local_model_and_shadow(tmp_path, monkeypatch):
    def respond(request, timeout):
        assert request.full_url == "http://127.0.0.1:18691/v1/chat/completions"
        return BytesIO(json.dumps({"model": llm.MODEL, "choices": [{"message": {"content": "SELECT amount_minor"}}]}).encode())
    monkeypatch.setattr(llm, "urlopen", respond)
    receipt = repair.prepare(tmp_path / "model", local_model=True)
    assert receipt["provider"] == llm.MODEL
    assert receipt["shadow"] == repair.EXPECTED
    assert receipt["status"] == "PENDING" and "applied" not in receipt


def test_wrong_column_stops_before_review(tmp_path, monkeypatch):
    monkeypatch.setattr(llm, "suggest", lambda: ("case_id", "SELECT case_id"))
    with pytest.raises(ValueError, match="Shadow build"):
        repair.prepare(tmp_path / "wrong", local_model=True)
    assert not (tmp_path / "wrong").exists()

