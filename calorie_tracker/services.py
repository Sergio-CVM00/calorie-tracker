"""Application use cases shared by future MCP and web interfaces."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Callable
from uuid import UUID, uuid4
from .domain import (
    Basis,
    DailyStatus,
    FoodEntry,
    MacroValues,
    ManualLabelEvidence,
    NutritionGoal,
    NutritionProgress,
    TRACKER_TIMEZONE,
    recalculate_totals,
    remaining_nutrition,
    total_nutrition,
)
from .repositories import TrackerRepository


Clock = Callable[[], datetime]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


class TrackerService:
    def __init__(self, repository: TrackerRepository, clock: Clock = utc_now) -> None:
        self._repository = repository
        self._clock = clock

    def set_goal(
        self,
        owner_id: UUID,
        target: MacroValues,
        *,
        label: str | None = None,
    ) -> NutritionGoal:
        if target.calories <= Decimal("0"):
            raise ValueError("goal calories must be positive")
        now = _utc(self._clock())
        previous = self._repository.get_goal(owner_id)
        goal = NutritionGoal(
            id=previous.id if previous else uuid4(),
            owner_id=owner_id,
            target=target,
            label=label.strip() if label else None,
            created_at=previous.created_at if previous else now,
            updated_at=now,
        )
        return self._repository.save_goal(goal)

    def get_goal(self, owner_id: UUID) -> NutritionGoal | None:
        return self._repository.get_goal(owner_id)

    def create_manual_label_entry(
        self,
        owner_id: UUID,
        *,
        name: str,
        quantity: Decimal,
        unit: str,
        basis: Basis,
        evidence: ManualLabelEvidence,
        consumed_at: datetime | None = None,
    ) -> FoodEntry:
        now = _utc(self._clock())
        consumed = _utc(consumed_at or now)
        entry = FoodEntry(
            id=uuid4(),
            owner_id=owner_id,
            name=name,
            consumed_at=consumed,
            local_date=consumed.astimezone(TRACKER_TIMEZONE).date(),
            quantity=quantity,
            unit=unit,
            basis=basis,
            nutrition=recalculate_totals(quantity, basis),
            evidence=evidence,
            created_at=now,
            updated_at=now,
        )
        return self._repository.create_entry(entry)

    def list_day(self, owner_id: UUID, local_date: date) -> list[FoodEntry]:
        return self._repository.list_entries(owner_id, local_date)

    def update_quantity(
        self, owner_id: UUID, entry_id: UUID, quantity: Decimal
    ) -> FoodEntry:
        entry = self._repository.get_entry(owner_id, entry_id)
        if entry is None:
            raise KeyError("entry not found")
        updated = replace(
            entry,
            quantity=quantity,
            nutrition=recalculate_totals(quantity, entry.basis),
            updated_at=_utc(self._clock()),
        )
        return self._repository.save_entry(updated)

    def delete_entry(self, owner_id: UUID, entry_id: UUID) -> bool:
        return self._repository.delete_entry(owner_id, entry_id)

    def daily_status(self, owner_id: UUID, local_date: date) -> DailyStatus:
        entries = tuple(self.list_day(owner_id, local_date))
        totals = total_nutrition(entries)
        goal = self.get_goal(owner_id)
        progress = NutritionProgress(
            goal=goal.target if goal else None,
            consumed=totals,
            remaining=remaining_nutrition(goal.target if goal else None, totals),
        )
        return DailyStatus(
            local_date=local_date,
            goal=goal,
            entries=entries,
            totals=totals,
            progress=progress,
            is_complete=totals.is_complete,
        )
