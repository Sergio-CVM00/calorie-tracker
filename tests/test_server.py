import pytest
from starlette.testclient import TestClient

import server


@pytest.fixture(autouse=True)
def empty_food_log():
    server.entries.clear()
    yield
    server.entries.clear()


def test_log_and_read_food():
    result = server.log_food(" Test sandwich ", 350)

    assert result["success"] is True
    assert result["entry"]["name"] == "Test sandwich"
    assert result["daily_calories"] == 350
    assert server.get_food_log()["total_calories"] == 350


def test_rejects_invalid_food():
    assert server.log_food(" ", 100) == {
        "success": False,
        "error": "name_required",
    }
    assert server.log_food("Banana", 0) == {
        "success": False,
        "error": "calories_must_be_positive",
    }


def test_clear_requires_confirmation():
    server.log_food("Banana", 105)

    assert server.clear_food_log() == {
        "success": False,
        "error": "confirmation_required",
    }
    assert len(server.entries) == 1

    assert server.clear_food_log(confirm=True) == {
        "success": True,
        "deleted_count": 1,
    }
    assert server.get_food_log()["entries"] == []


def test_health_check_does_not_expose_entries():
    server.log_food("Banana", 105)

    with TestClient(server.mcp.streamable_http_app()) as client:
        response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "storage": "memory"}


def test_local_server_binds_to_loopback_by_default():
    assert server.bind_host == "127.0.0.1"
    assert server.mcp.settings.host == "127.0.0.1"
