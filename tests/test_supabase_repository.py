from datetime import date, datetime, timezone
from decimal import Decimal
import json
from uuid import UUID

import httpx

from calorie_tracker.domain import Basis, FoodEntry, MacroValues, ManualLabelEvidence, NutritionGoal
from calorie_tracker.supabase_repository import SupabaseTrackerRepository


OWNER = UUID("aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa")
ENTRY_ID = UUID("bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb")
GOAL_ID = UUID("cccccccc-cccc-cccc-cccc-cccccccccccc")
NOW = datetime(2026, 7, 27, 10, 30, tzinfo=timezone.utc)


def entry_row(*, quantity: str = "150.500", calories: str = "376.250") -> dict[str, str | None]:
    return {
        "id": str(ENTRY_ID),
        "owner_id": str(OWNER),
        "name": "Protein bread",
        "consumed_at": "2026-07-27T10:30:00+00:00",
        "local_date": "2026-07-27",
        "quantity": quantity,
        "unit": "g",
        "basis_quantity": "100.000",
        "basis_unit": "g",
        "calories_per_basis": "250.000",
        "protein_g_per_basis": "20.000",
        "carbohydrates_g_per_basis": "30.000",
        "fat_g_per_basis": None,
        "calories": calories,
        "protein_g": "30.100",
        "carbohydrates_g": "45.150",
        "fat_g": None,
        "source_type": "user_label",
        "source_name": "Package label",
        "source_url": None,
        "source_reference": "Photo of the nutrition panel",
        "source_retrieved_at": "2026-07-27T10:00:00+00:00",
        "created_at": "2026-07-27T10:30:00+00:00",
        "updated_at": "2026-07-27T10:30:00+00:00",
    }


def goal_row() -> dict[str, str | None]:
    return {
        "id": str(GOAL_ID),
        "owner_id": str(OWNER),
        "label": "Training day",
        "calories": "2200.00",
        "protein_g": "150.00",
        "carbohydrates_g": None,
        "fat_g": "65.00",
        "timezone": "Europe/Madrid",
        "created_at": "2026-07-27T09:00:00+00:00",
        "updated_at": "2026-07-27T10:00:00+00:00",
    }


def repository(handler):
    return SupabaseTrackerRepository(
        "https://example.supabase.co/",
        "publishable-test-key",
        "verified-user-token",
        httpx.Client(transport=httpx.MockTransport(handler)),
    )


def domain_entry(*, quantity: Decimal = Decimal("150.5")) -> FoodEntry:
    basis = Basis(
        quantity=Decimal("100"),
        unit="g",
        nutrition=MacroValues(
            calories=Decimal("250"),
            protein_g=Decimal("20"),
            carbohydrates_g=Decimal("30"),
        ),
    )
    return FoodEntry(
        id=ENTRY_ID,
        owner_id=OWNER,
        name="Protein bread",
        consumed_at=NOW,
        local_date=date(2026, 7, 27),
        quantity=quantity,
        unit="g",
        basis=basis,
        nutrition=MacroValues(
            calories=Decimal("376.25"),
            protein_g=Decimal("30.1"),
            carbohydrates_g=Decimal("45.15"),
        ),
        evidence=ManualLabelEvidence(
            source_name="Package label",
            source_url=None,
            reference="Photo of the nutrition panel",
            retrieved_at=NOW,
        ),
        created_at=NOW,
        updated_at=NOW,
    )


def test_list_entries_sends_user_headers_and_owner_filter_and_maps_rows():
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        return httpx.Response(200, json=[entry_row()], request=request)

    entries = repository(handler).list_entries(OWNER, date(2026, 7, 27))

    assert len(entries) == 1
    assert entries[0].id == ENTRY_ID
    assert entries[0].nutrition.calories == Decimal("376.250")
    assert entries[0].basis.nutrition.protein_g == Decimal("20.000")
    assert entries[0].evidence.reference == "Photo of the nutrition panel"
    assert received[0].url.path == "/rest/v1/food_entries"
    assert received[0].url.params["owner_id"] == f"eq.{OWNER}"
    assert received[0].url.params["local_date"] == "eq.2026-07-27"
    assert received[0].headers["apikey"] == "publishable-test-key"
    assert received[0].headers["authorization"] == "Bearer verified-user-token"


def test_save_goal_patches_owner_scoped_row_then_creates_if_absent():
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        if request.method == "PATCH":
            return httpx.Response(200, json=[], request=request)
        return httpx.Response(201, json=[goal_row()], request=request)

    goal = NutritionGoal(
        id=GOAL_ID,
        owner_id=OWNER,
        target=MacroValues(Decimal("2200"), Decimal("150"), None, Decimal("65")),
        label="Training day",
        created_at=NOW,
        updated_at=NOW,
    )

    saved = repository(handler).save_goal(goal)

    assert saved.id == GOAL_ID
    patch, post = received
    assert patch.method == "PATCH"
    assert patch.url.params["id"] == f"eq.{GOAL_ID}"
    assert patch.url.params["owner_id"] == f"eq.{OWNER}"
    assert json.loads(patch.content) == {
        "label": "Training day",
        "calories": "2200",
        "protein_g": "150",
        "carbohydrates_g": None,
        "fat_g": "65",
        "timezone": "Europe/Madrid",
    }
    assert post.method == "POST"
    assert json.loads(post.content)["owner_id"] == str(OWNER)


def test_save_entry_updates_only_quantity_and_maps_trigger_response():
    received: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        received.append(request)
        return httpx.Response(200, json=[entry_row()], request=request)

    saved = repository(handler).save_entry(domain_entry())

    assert saved.quantity == Decimal("150.500")
    assert saved.nutrition.calories == Decimal("376.250")
    request = received[0]
    assert request.method == "PATCH"
    assert request.url.params["id"] == f"eq.{ENTRY_ID}"
    assert request.url.params["owner_id"] == f"eq.{OWNER}"
    assert json.loads(request.content) == {"quantity": "150.5"}
