from datetime import date

from app import main as main_module
from app.services.ai_service import AIServiceError


def create_memory(client, headers, information, valid_from=None):
    body = {
        "information": information,
        "category": "Technology",
        "confidence": 0.9,
        "source": "test",
    }
    if valid_from:
        body["valid_from"] = valid_from
    return client.post("/api/memories", json=body, headers=headers)


def test_duplicate_detection_and_conflict_resolution_preserve_history(client, auth_headers):
    first = create_memory(client, auth_headers, "Our company uses MySQL")
    assert first.status_code == 200
    first_memory = first.json()["memory"]
    duplicate = create_memory(client, auth_headers, "Our company uses MySQL")
    assert duplicate.json()["classification"] == "duplicate"

    changed = create_memory(client, auth_headers, "Our company uses PostgreSQL")
    assert changed.json()["classification"] == "conflict"
    conflict_id = changed.json()["conflict_id"]
    assert changed.json()["memory"]["status"] == "disputed"

    resolved = client.post(
        f"/api/conflicts/{conflict_id}/resolve",
        json={"action": "accept_new", "notes": "Confirmed migration"},
        headers=auth_headers,
    )
    assert resolved.status_code == 200
    old_detail = client.get(f"/api/memories/{first_memory['id']}", headers=auth_headers).json()
    assert old_detail["memory"]["status"] == "historical"
    assert old_detail["versions"]
    assert client.get(f"/api/conflicts/{conflict_id}/history", headers=auth_headers).json()[0]["action"] == "accept_new"
    graph = client.get("/api/graph", headers=auth_headers).json()
    assert any(edge["type"] == "contradiction" for edge in graph["edges"])


def test_semantically_duplicate_fact_keeps_one_memory_and_adds_source(client, auth_headers):
    first = create_memory(client, auth_headers, "Our company uses MySQL")
    second = create_memory(client, auth_headers, "Company uses MySQL")
    assert first.json()["classification"] == "new"
    assert second.json()["classification"] == "duplicate"
    memories = client.get("/api/memories", headers=auth_headers).json()
    assert len(memories) == 1
    details = client.get(f"/api/memories/{memories[0]['id']}", headers=auth_headers).json()
    assert len(details["sources"]) == 2
    assert details["connected_memories"] == []


def test_context_dependent_memories_are_preserved_together(client, auth_headers):
    first = create_memory(client, auth_headers, "Aisha works in HR during weekdays")
    second = create_memory(client, auth_headers, "Aisha works in IT during weekends")
    assert first.json()["classification"] == "new"
    assert second.json()["classification"] == "conflict"
    conflicts = client.get("/api/conflicts", headers=auth_headers).json()
    assert conflicts[0]["conflict_type"] == "context-dependent"
    kept = client.post(
        f"/api/conflicts/{conflicts[0]['id']}/resolve",
        headers=auth_headers,
        json={"action": "keep_context"},
    )
    assert kept.status_code == 200
    statuses = {item["status"] for item in client.get("/api/memories", headers=auth_headers).json()}
    assert statuses == {"context-dependent"}


def test_fact_splitting_temporal_edit_and_historical_query(client, auth_headers):
    response = client.post("/api/chat", headers=auth_headers, json={
        "message": "Our company had 50 employees and uses MySQL."
    })
    assert response.status_code == 200
    memories = client.get("/api/memories", headers=auth_headers).json()
    assert len(memories) == 2
    employee_memory = next(item for item in memories if "employees" in item["information"].lower())

    edited = client.put(
        f"/api/memories/{employee_memory['id']}",
        headers=auth_headers,
        json={"information": "Our company had 75 employees", "reason": "Staffing update"},
    )
    assert edited.status_code == 200
    past = client.get("/api/timeline/date", params={"date": date.today().isoformat()}, headers=auth_headers)
    assert any("50 employees" in item["information"] for item in past.json())
    timeline = client.get("/api/timeline", headers=auth_headers).json()
    assert any("75 employees" in item["information"] for item in timeline)


def test_chat_is_grounded_and_settings_are_persisted(client, auth_headers):
    stored = client.post("/api/chat", headers=auth_headers, json={
        "message": "Our company uses PostgreSQL."
    })
    assert stored.status_code == 200
    answer = client.post("/api/chat", headers=auth_headers, json={
        "message": "Which database does our company currently use?",
        "conversation_id": stored.json()["conversation_id"],
    })
    assert answer.status_code == 200
    assert "PostgreSQL" in answer.json()["answer"]
    assert answer.json()["sources"]

    settings = client.put("/api/settings", headers=auth_headers, json={
        "confidence_threshold": 0.85,
        "retention_days": 180,
    })
    assert settings.status_code == 200
    persisted = client.get("/api/settings", headers=auth_headers).json()
    assert persisted["confidence_threshold"] == 0.85
    assert persisted["retention_days"] == 180
    profile = client.put("/api/auth/me", headers=auth_headers, json={
        "name": "Updated Owner",
        "email": "updated-owner@example.com",
    })
    assert profile.status_code == 200
    assert client.get("/api/auth/me", headers=auth_headers).json()["email"] == "updated-owner@example.com"


def test_chat_excludes_weakly_related_memories(client, auth_headers):
    stored = client.post("/api/chat", headers=auth_headers, json={
        "message": "My project codename is Cedar-47 and my favorite test color is teal."
    })
    assert stored.status_code == 200
    unrelated = create_memory(client, auth_headers, "The Atlas project status is completed")
    assert unrelated.status_code == 200

    answer = client.post("/api/chat", headers=auth_headers, json={
        "message": "What is my project codename and favorite test color?"
    })

    assert answer.status_code == 200
    assert "Cedar-47" in answer.json()["answer"]
    assert "teal" in answer.json()["answer"]
    assert "Atlas" not in answer.json()["answer"]


def test_migration_is_classified_as_update_and_old_value_remains_retrievable(client, auth_headers):
    first = create_memory(client, auth_headers, "Our company uses MySQL")
    assert first.status_code == 200
    changed = create_memory(client, auth_headers, "Our company migrated to PostgreSQL")
    assert changed.status_code == 200
    conflict_id = changed.json()["conflict_id"]
    conflict = client.get("/api/conflicts", headers=auth_headers).json()[0]
    assert conflict["conflict_type"] == "updated"

    resolved = client.post(
        f"/api/conflicts/{conflict_id}/resolve",
        headers=auth_headers,
        json={"action": "accept_new", "notes": "Confirmed migration"},
    )
    assert resolved.status_code == 200

    current = client.post("/api/chat", headers=auth_headers, json={
        "message": "Which database does our company currently use?"
    })
    historical = client.post("/api/chat", headers=auth_headers, json={
        "message": "Which database did our company use previously?"
    })
    assert "PostgreSQL" in current.json()["answer"]
    assert "MySQL" not in current.json()["answer"]
    assert "MySQL" in historical.json()["answer"]


def test_validation_user_isolation_and_logout_revocation(client, auth_headers):
    invalid = client.post("/api/memories", headers=auth_headers, json={
        "information": "Invalid confidence", "confidence": 4,
    })
    assert invalid.status_code == 422

    other = client.post("/api/auth/register", json={
        "name": "Other User",
        "email": "other@example.com",
        "password": "another-password-123",
    })
    other_headers = {"Authorization": f"Bearer {other.json()['access_token']}"}
    assert client.get("/api/memories", headers=other_headers).json() == []

    assert client.post("/api/auth/logout", headers=auth_headers).status_code == 200
    assert client.get("/api/auth/me", headers=auth_headers).status_code == 401


def test_authentication_attempts_are_rate_limited(client):
    for _ in range(30):
        response = client.post("/api/auth/login", json={
            "email": "unknown@example.com",
            "password": "not-a-valid-password",
        })
        assert response.status_code == 401
    blocked = client.post("/api/auth/login", json={
        "email": "unknown@example.com",
        "password": "not-a-valid-password",
    })
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_ai_validation_endpoint_returns_verified_model(client, auth_headers, monkeypatch):
    monkeypatch.setattr(main_module, "is_configured", lambda: True)
    monkeypatch.setattr(main_module, "validate_connection", lambda: "gpt-4o-mini")
    response = client.post("/api/settings/ai/validate", headers=auth_headers)
    assert response.status_code == 200
    assert response.json() == {
        "status": "validated",
        "provider": "OpenAI",
        "model": "gpt-4o-mini",
    }


def test_ai_requests_are_limited_per_user_to_99_per_hour(client, auth_headers, monkeypatch):
    monkeypatch.setattr(main_module, "is_configured", lambda: True)
    monkeypatch.setattr(main_module, "validate_connection", lambda: "gpt-4o-mini")

    for _ in range(main_module.AI_REQUEST_LIMIT):
        response = client.post("/api/settings/ai/validate", headers=auth_headers)
        assert response.status_code == 200

    blocked = client.post("/api/settings/ai/validate", headers=auth_headers)
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0

    other_user = client.post("/api/auth/register", json={
        "name": "Other User",
        "email": "other@example.com",
        "password": "test-password-123",
    })
    other_headers = {"Authorization": f"Bearer {other_user.json()['access_token']}"}
    allowed = client.post("/api/settings/ai/validate", headers=other_headers)
    assert allowed.status_code == 200
    assert client.get("/api/settings", headers=auth_headers).status_code == 200


def test_ai_validation_endpoint_returns_safe_provider_error(client, auth_headers, monkeypatch):
    monkeypatch.setattr(main_module, "is_configured", lambda: True)

    def fail_validation():
        raise AIServiceError("OpenAI validation failed (AuthenticationError).")

    monkeypatch.setattr(main_module, "validate_connection", fail_validation)
    response = client.post("/api/settings/ai/validate", headers=auth_headers)
    assert response.status_code == 502
    assert response.json()["detail"] == "OpenAI validation failed (AuthenticationError)."
