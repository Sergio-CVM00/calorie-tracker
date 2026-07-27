"""JSON-friendly operations shared by the MCP transport and future web UI.

This module deliberately does not know how an owner was authenticated.  The
trusted composition root constructs :class:`TrackerMcpInterface` with the
owner UUID derived from the verified request token; none of its operations
accept an ``owner_id`` argument.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable, Mapping
from uuid import UUID

from .domain import (
    Basis,
    DailyStatus,
    FoodEntry,
    MacroValues,
    ManualLabelEvidence,
    NutritionGoal,
    TRACKER_TIMEZONE,
)
from .services import TrackerService, utc_now


Clock = Callable[[], datetime]

# Kept independent of FastMCP so server.py can map this directly to its
# framework's annotations without leaking a transport dependency into the core.
TOOL_ANNOTATIONS: Mapping[str, Mapping[str, bool]] = {
    "set_nutrition_goal": {"readOnlyHint": False, "idempotentHint": False},
    "get_nutrition_goal": {"readOnlyHint": True},
    "log_manual_label_food": {"readOnlyHint": False},
    "get_daily_status": {"readOnlyHint": True},
    "list_food_entries": {"readOnlyHint": True},
    "update_food_entry_quantity": {"readOnlyHint": False, "idempotentHint": False},
    "delete_food_entry": {
        "readOnlyHint": False,
        "destructiveHint": True,
        "idempotentHint": False,
    },
}


class TrackerMcpInterface:
    """Async, JSON-primitive operations for one already-authorized owner."""

    def __init__(
        self,
        service: TrackerService,
        owner_id: UUID,
        *,
        clock: Clock = utc_now,
    ) -> None:
        self._service = service
        self._owner_id = owner_id
        self._clock = clock

    async def set_nutrition_goal(
        self,
        *,
        calories: str | int | float,
        protein_g: str | int | float | None = None,
        carbohydrates_g: str | int | float | None = None,
        fat_g: str | int | float | None = None,
        label: str | None = None,
    ) -> dict[str, Any]:
        """Set the active daily macro-calorie goal for the authenticated owner."""
        goal = self._service.set_goal(
            self._owner_id,
            MacroValues(
                calories=_decimal(calories, "calories"),
                protein_g=_optional_decimal(protein_g, "protein_g"),
                carbohydrates_g=_optional_decimal(
                    carbohydrates_g, "carbohydrates_g"
                ),
                fat_g=_optional_decimal(fat_g, "fat_g"),
            ),
            label=label,
        )
        return _goal_payload(goal)

    async def get_nutrition_goal(self) -> dict[str, Any] | None:
        """Return the active goal, or ``null`` if one has not been set."""
        goal = self._service.get_goal(self._owner_id)
        return None if goal is None else _goal_payload(goal)

    async def log_manual_label_food(
        self,
        *,
        name: str,
        quantity: str | int | float,
        unit: str,
        basis_quantity: str | int | float,
        basis_unit: str,
        calories_per_basis: str | int | float,
        protein_g_per_basis: str | int | float | None = None,
        carbohydrates_g_per_basis: str | int | float | None = None,
        fat_g_per_basis: str | int | float | None = None,
        source_name: str,
        source_reference: str,
        source_url: str | None = None,
        consumed_at: str | None = None,
    ) -> dict[str, Any]:
        """Log food with an attributable manual nutrition-label source."""
        evidence_now = _utc(self._clock())
        entry = self._service.create_manual_label_entry(
            self._owner_id,
            name=name,
            quantity=_decimal(quantity, "quantity"),
            unit=unit,
            basis=Basis(
                quantity=_decimal(basis_quantity, "basis_quantity"),
                unit=basis_unit,
                nutrition=MacroValues(
                    calories=_decimal(calories_per_basis, "calories_per_basis"),
                    protein_g=_optional_decimal(
                        protein_g_per_basis, "protein_g_per_basis"
                    ),
                    carbohydrates_g=_optional_decimal(
                        carbohydrates_g_per_basis,
                        "carbohydrates_g_per_basis",
                    ),
                    fat_g=_optional_decimal(fat_g_per_basis, "fat_g_per_basis"),
                ),
            ),
            evidence=ManualLabelEvidence(
                source_name=source_name,
                retrieved_at=evidence_now,
                reference=source_reference,
                source_url=source_url,
            ),
            consumed_at=_optional_datetime(consumed_at, "consumed_at"),
        )
        return _entry_payload(entry)

    async def get_daily_status(
        self, *, local_date: str | None = None
    ) -> dict[str, Any]:
        """Return entries, totals, remaining macros, and goal for one Madrid day."""
        status = self._service.daily_status(
            self._owner_id, _local_date(local_date, self._clock)
        )
        return _daily_status_payload(status)

    async def list_food_entries(
        self, *, local_date: str | None = None
    ) -> list[dict[str, Any]]:
        """List one day's entries in consumption order."""
        entries = self._service.list_day(
            self._owner_id, _local_date(local_date, self._clock)
        )
        return [_entry_payload(entry) for entry in entries]

    async def update_food_entry_quantity(
        self, *, entry_id: str, quantity: str | int | float
    ) -> dict[str, Any]:
        """Change a logged quantity and recalculate totals from saved label facts."""
        entry = self._service.update_quantity(
            self._owner_id,
            _uuid(entry_id, "entry_id"),
            _decimal(quantity, "quantity"),
        )
        return _entry_payload(entry)

    async def delete_food_entry(self, *, entry_id: str) -> dict[str, Any]:
        """Delete one entry. The server should present a confirmation to the user."""
        parsed_id = _uuid(entry_id, "entry_id")
        return {
            "entry_id": str(parsed_id),
            "deleted": self._service.delete_entry(self._owner_id, parsed_id),
        }


def _decimal(value: str | int | float, field_name: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        raise TypeError(f"{field_name} must be a JSON number or decimal string")
    try:
        decimal = Decimal(str(value))
    except (InvalidOperation, ValueError) as error:
        raise ValueError(f"{field_name} must be a valid decimal") from error
    if not decimal.is_finite():
        raise ValueError(f"{field_name} must be finite")
    return decimal


def _optional_decimal(
    value: str | int | float | None, field_name: str
) -> Decimal | None:
    return None if value is None else _decimal(value, field_name)


def _uuid(value: str, field_name: str) -> UUID:
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be a UUID string")
    try:
        return UUID(value)
    except ValueError as error:
        raise ValueError(f"{field_name} must be a valid UUID") from error


def _optional_datetime(value: str | None, field_name: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{field_name} must be an ISO-8601 timestamp string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError(f"{field_name} must be an ISO-8601 timestamp") from error
    return _utc(parsed)


def _local_date(value: str | None, clock: Clock) -> date:
    if value is None:
        return _utc(clock()).astimezone(TRACKER_TIMEZONE).date()
    if not isinstance(value, str):
        raise TypeError("local_date must be an ISO-8601 date string")
    try:
        return date.fromisoformat(value)
    except ValueError as error:
        raise ValueError("local_date must be an ISO-8601 date") from error


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


def _decimal_payload(value: Decimal | None) -> str | None:
    return None if value is None else format(value.normalize(), "f")


def _macro_payload(values: MacroValues) -> dict[str, str | None]:
    return {
        "calories": _decimal_payload(values.calories),
        "protein_g": _decimal_payload(values.protein_g),
        "carbohydrates_g": _decimal_payload(values.carbohydrates_g),
        "fat_g": _decimal_payload(values.fat_g),
    }


def _goal_payload(goal: NutritionGoal) -> dict[str, Any]:
    return {
        "id": str(goal.id),
        "label": goal.label,
        "target": _macro_payload(goal.target),
        "created_at": goal.created_at.isoformat(),
        "updated_at": goal.updated_at.isoformat(),
    }


def _entry_payload(entry: FoodEntry) -> dict[str, Any]:
    return {
        "id": str(entry.id),
        "name": entry.name,
        "consumed_at": entry.consumed_at.isoformat(),
        "local_date": entry.local_date.isoformat(),
        "quantity": _decimal_payload(entry.quantity),
        "unit": entry.unit,
        "nutrition": _macro_payload(entry.nutrition),
        "basis": {
            "quantity": _decimal_payload(entry.basis.quantity),
            "unit": entry.basis.unit,
            "nutrition": _macro_payload(entry.basis.nutrition),
        },
        "source": {
            "type": "user_label",
            "name": entry.evidence.source_name,
            "reference": entry.evidence.reference,
            "url": entry.evidence.source_url,
            "retrieved_at": entry.evidence.retrieved_at.isoformat(),
        },
        "created_at": entry.created_at.isoformat(),
        "updated_at": entry.updated_at.isoformat(),
    }


def _daily_status_payload(status: DailyStatus) -> dict[str, Any]:
    return {
        "local_date": status.local_date.isoformat(),
        "goal": None if status.goal is None else _goal_payload(status.goal),
        "entries": [_entry_payload(entry) for entry in status.entries],
        "totals": _macro_payload(status.totals),
        "remaining": (
            None
            if status.progress.remaining is None
            else _macro_payload(status.progress.remaining)
        ),
        "is_complete": status.is_complete,
    }
