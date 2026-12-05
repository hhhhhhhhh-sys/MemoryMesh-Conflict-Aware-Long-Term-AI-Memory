import json
from types import SimpleNamespace

import pytest
from openai import OpenAIError

from app.services import ai_service
from app.services.ai_service import AIServiceError
from app.services.memory_engine import Fact


def fake_response(content):
    return SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
    )


def test_openai_fact_extraction_uses_validated_atomic_facts(monkeypatch):
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return fake_response(json.dumps({
                "facts": [{
                    "information": "The company uses PostgreSQL",
                    "category": "Technology",
                    "entity": "company",
                    "predicate": "database",
                    "value": "postgresql",
                }]
            }))

    monkeypatch.setattr(ai_service, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai_service, "_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())),
    )
    facts = ai_service.extract_facts("The company uses PostgreSQL")
    assert len(facts) == 1
    assert facts[0].predicate == "database"
    assert "untrusted data" in captured["messages"][0]["content"]


def test_openai_answer_is_generated_only_with_retrieved_records(monkeypatch):
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return fake_response("The company uses PostgreSQL.")

    monkeypatch.setattr(ai_service, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai_service, "_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())),
    )
    result = ai_service.grounded_answer("Which database?", [{
        "id": "memory-1",
        "information": "The company uses PostgreSQL",
    }])
    assert result == "The company uses PostgreSQL."
    assert "memory_records" in captured["messages"][1]["content"]
    assert "only the provided memory records" in captured["messages"][0]["content"]


def test_openai_conflict_assessment_recommends_human_review(monkeypatch):
    class FakeCompletions:
        def create(self, **kwargs):
            return fake_response(json.dumps({
                "classification": "context-dependent",
                "rationale": "The statements apply during different periods.",
                "recommendation": "Keep both and confirm the dates.",
            }))

    monkeypatch.setattr(ai_service, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai_service, "_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())),
    )
    classification, rationale, recommendation = ai_service.assess_conflict(
        {
            "information": "The employee is in HR",
            "category": "People",
            "entity": "alex",
            "predicate": "department",
            "value": "hr",
            "context": "",
            "source": "chat",
            "confidence": 0.7,
            "valid_from": "2026-01-01",
            "valid_until": None,
            "verification_status": "unverified",
        },
        Fact("The employee is in IT during weekdays", "People", "alex", "department", "it", "weekdays"),
    )
    assert classification == "context-dependent"
    assert "different periods" in rationale
    assert "confirm the dates" in recommendation


def test_openai_connection_validation_uses_small_synthetic_prompt(monkeypatch):
    captured = {}

    class FakeCompletions:
        def create(self, **kwargs):
            captured.update(kwargs)
            return fake_response("OK")

    monkeypatch.setattr(ai_service, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai_service, "_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())),
    )

    assert ai_service.validate_connection() == "gpt-4o-mini"
    assert captured["messages"] == [{"role": "user", "content": "Reply with OK only."}]
    assert captured["max_tokens"] == 5


def test_openai_connection_validation_reports_failure_without_raw_error(monkeypatch):
    class FakeCompletions:
        def create(self, **kwargs):
            raise OpenAIError("sensitive provider details")

    monkeypatch.setattr(ai_service, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai_service, "_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())),
    )

    with pytest.raises(AIServiceError, match="OpenAIError") as error:
        ai_service.validate_connection()
    assert "sensitive provider details" not in str(error.value)


def test_openai_connection_validation_rejects_missing_key(monkeypatch):
    monkeypatch.setattr(ai_service, "is_configured", lambda: False)
    with pytest.raises(AIServiceError, match="OPENAI_API_KEY is missing"):
        ai_service.validate_connection()


def test_openai_connection_validation_explains_exhausted_quota(monkeypatch):
    class RateLimitError(OpenAIError):
        code = "insufficient_quota"

    class FakeCompletions:
        def create(self, **kwargs):
            raise RateLimitError("provider details are intentionally omitted")

    monkeypatch.setattr(ai_service, "is_configured", lambda: True)
    monkeypatch.setattr(
        ai_service, "_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions())),
    )

    with pytest.raises(AIServiceError) as error:
        ai_service.validate_connection()
    assert "RateLimitError: insufficient_quota" in str(error.value)
    assert "billing/credits" in str(error.value)
    assert "provider details" not in str(error.value)
