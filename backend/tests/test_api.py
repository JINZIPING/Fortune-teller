import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app


client = TestClient(app)


@pytest.fixture(autouse=True)
def disable_access_password(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("FRIEND_ACCESS_PASSWORD", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def valid_payload() -> dict:
    return {
        "access_password": "friend-pass",
        "paradigm": "ziping",
        "primary_axis": "ziping",
        "gender": "female",
        "birth_datetime": "1990-01-01T12:30:00+08:00",
        "birthplace": "浙江",
        "current_age": 36,
        "solar_time_status": "uncorrected",
        "known_events": [
            {"year": 2018, "category": "事业", "description": "转换行业"},
            {"year": 2020, "category": "家庭", "description": "搬家"},
            {"year": 2024, "category": "感情", "description": "关系状态变化"},
        ],
        "analysis_areas": ["career", "timing"],
        "question": "2026 年要不要离职创业？",
        "depth": "focused",
    }


def test_health_loads_knowledge() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["knowledge_loaded"] is True
    assert len(payload["knowledge_version"]) == 64


def test_reading_completed_for_valid_payload() -> None:
    response = client.post("/api/readings", json=valid_payload())
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "completed"
    assert payload["primary_axis"] == "ziping"
    assert payload["chart_contexts"]["ziping"]["chart"]["day"]["gan"] == "丙"
    assert payload["approved_findings"]


def test_reading_needs_input_for_too_few_event_categories() -> None:
    payload = valid_payload()
    payload["known_events"] = [
        {"year": 2018, "category": "事业", "description": "转换行业"},
        {"year": 2020, "category": "事业", "description": "升职"},
        {"year": 2024, "category": "事业", "description": "换团队"},
    ]
    response = client.post("/api/readings", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_input"
    assert body["input_issues"]


def test_reading_rejects_wrong_access_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FRIEND_ACCESS_PASSWORD", "correct-pass")
    get_settings.cache_clear()
    payload = valid_payload()
    payload["access_password"] = "wrong-pass"

    response = client.post("/api/readings", json=payload)

    assert response.status_code == 401
    assert response.json()["detail"] == "访问码不正确"


def test_ziping_requires_supported_china_province() -> None:
    payload = valid_payload()
    payload["birthplace"] = "Singapore"

    response = client.post("/api/readings", json=payload)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_input"
    assert body["input_issues"][0]["field"] == "birthplace"
