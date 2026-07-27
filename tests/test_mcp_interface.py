import asyncio
from datetime import datetime, timezone
from uuid import UUID

import pytest

from calorie_tracker import MemoryTrackerRepository, TrackerService
from calorie_tracker.mcp_interface import TOOL_ANNOTATIONS, TrackerMcpInterface


OWNER = UUID("00000000-0000-0000-0000-000000000001")
NOW = datetime(2026, 7, 27, 10, 30, tzinfo=timezone.utc)


def interface() -> TrackerMcpInterface:
    service = TrackerService(MemoryTrackerRepository(), clock=lambda: NOW)
    return TrackerMcpInterface(service, OWNER, clock=lambda: NOW)


def test_goal_and_daily_status_are_json_primitive_payloads():
    tracker = interface()

    goal = asyncio.run(tracker.set_nutrition_goal(
        calories="2000",
        protein_g=150,
        carbohydrates_g="250",
        fat_g=70,
        label="cut",
    ))
    status = asyncio.run(tracker.get_daily_status(local_date="2026-07-27"))

    assert goal["target"] == {
        "calories": "2000",
        "protein_g": "150",
        "carbohydrates_g": "250",
        "fat_g": "70",
    }
    assert status["goal"] == goal
    assert status["entries"] == []
    assert status["remaining"]["calories"] == "2000"


def test_log_update_list_and_delete_recalculate_from_label_basis():
    tracker = interface()

    entry = asyncio.run(tracker.log_manual_label_food(
        name="Protein bread",
        quantity="150",
        unit="g",
        basis_quantity="100",
        basis_unit="g",
        calories_per_basis="250",
        protein_g_per_basis="20",
        carbohydrates_g_per_basis="10",
        fat_g_per_basis="5",
        source_name="Mercadona packet",
        source_reference="Back nutrition panel",
        source_url="https://example.test/bread",
        consumed_at="2026-07-27T08:00:00Z",
    ))
    updated = asyncio.run(tracker.update_food_entry_quantity(
        entry_id=entry["id"], quantity="200"
    ))
    entries = asyncio.run(tracker.list_food_entries(local_date="2026-07-27"))
    deleted = asyncio.run(tracker.delete_food_entry(entry_id=entry["id"]))

    assert entry["nutrition"]["calories"] == "375"
    assert updated["nutrition"] == {
        "calories": "500",
        "protein_g": "40",
        "carbohydrates_g": "20",
        "fat_g": "10",
    }
    assert entries == [updated]
    assert deleted == {"entry_id": entry["id"], "deleted": True}
    assert asyncio.run(tracker.list_food_entries(local_date="2026-07-27")) == []


def test_tool_operations_never_accept_an_owner_id_argument():
    tracker = interface()

    with pytest.raises(TypeError, match="owner_id"):
        asyncio.run(tracker.get_nutrition_goal(owner_id=str(OWNER)))  # type: ignore[call-arg]


def test_invalid_tool_primitives_are_rejected_before_domain_calls():
    tracker = interface()

    with pytest.raises(ValueError, match="calories"):
        asyncio.run(tracker.set_nutrition_goal(calories="not-a-number"))
    with pytest.raises(ValueError, match="local_date"):
        asyncio.run(tracker.get_daily_status(local_date="27/07/2026"))
    with pytest.raises(ValueError, match="entry_id"):
        asyncio.run(tracker.delete_food_entry(entry_id="not-a-uuid"))


def test_annotation_mapping_marks_reads_and_delete_risk():
    assert TOOL_ANNOTATIONS["get_daily_status"]["readOnlyHint"] is True
    assert TOOL_ANNOTATIONS["delete_food_entry"] == {
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
    }
