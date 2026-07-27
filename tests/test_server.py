import asyncio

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


def test_phase_two_tools_share_the_composed_memory_repository():
    goal = asyncio.run(
        server.set_nutrition_goal(
            calories="2100",
            protein_g="150",
            label="maintenance",
        )
    )
    entry = asyncio.run(
        server.log_manual_label_food(
            name="Protein bread",
            quantity="150",
            unit="g",
            basis_quantity="100",
            basis_unit="g",
            calories_per_basis="250",
            protein_g_per_basis="20",
            source_name="Product packet",
            source_reference="Nutrition panel",
            consumed_at="2026-07-27T08:00:00Z",
        )
    )
    updated = asyncio.run(
        server.update_food_entry_quantity(entry["id"], "200")
    )
    status = asyncio.run(server.get_daily_status("2026-07-27"))

    assert goal["target"]["calories"] == "2100"
    assert updated["nutrition"]["calories"] == "500"
    assert status["totals"]["calories"] == "500"
    assert status["remaining"]["calories"] == "1600"


def test_delete_entry_requires_explicit_confirmation():
    entry = asyncio.run(
        server.log_manual_label_food(
            name="Banana label test",
            quantity="100",
            unit="g",
            basis_quantity="100",
            basis_unit="g",
            calories_per_basis="89",
            source_name="Owner label",
            source_reference="Photo 1",
        )
    )

    rejected = asyncio.run(server.delete_food_entry(entry["id"]))
    deleted = asyncio.run(server.delete_food_entry(entry["id"], confirm=True))

    assert rejected["error"] == "confirmation_required"
    assert deleted == {"entry_id": entry["id"], "deleted": True}


def test_mcp_tools_advertise_noauth_only_in_memory_mode():
    tools = asyncio.run(server.mcp.list_tools())
    phase_two = next(tool for tool in tools if tool.name == "get_daily_status")

    assert phase_two.meta["securitySchemes"] == [{"type": "noauth"}]
