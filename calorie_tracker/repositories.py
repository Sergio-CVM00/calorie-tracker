"""Storage boundary and an in-memory implementation for application tests."""

from __future__ import annotations

from datetime import date
from typing import Protocol
from uuid import UUID

from .domain import FoodEntry, NutritionGoal


class TrackerRepository(Protocol):
    def get_goal(self, owner_id: UUID) -> NutritionGoal | None: ...

    def save_goal(self, goal: NutritionGoal) -> NutritionGoal: ...

    def create_entry(self, entry: FoodEntry) -> FoodEntry: ...

    def get_entry(self, owner_id: UUID, entry_id: UUID) -> FoodEntry | None: ...

    def list_entries(self, owner_id: UUID, local_date: date) -> list[FoodEntry]: ...

    def save_entry(self, entry: FoodEntry) -> FoodEntry: ...

    def delete_entry(self, owner_id: UUID, entry_id: UUID) -> bool: ...


class MemoryTrackerRepository:
    """Simple owner-scoped repository; it deliberately has no persistence."""

    def __init__(self) -> None:
        self._goals: dict[UUID, NutritionGoal] = {}
        self._entries: dict[UUID, FoodEntry] = {}

    def get_goal(self, owner_id: UUID) -> NutritionGoal | None:
        return self._goals.get(owner_id)

    def save_goal(self, goal: NutritionGoal) -> NutritionGoal:
        self._goals[goal.owner_id] = goal
        return goal

    def create_entry(self, entry: FoodEntry) -> FoodEntry:
        if entry.id in self._entries:
            raise ValueError("entry already exists")
        self._entries[entry.id] = entry
        return entry

    def get_entry(self, owner_id: UUID, entry_id: UUID) -> FoodEntry | None:
        entry = self._entries.get(entry_id)
        return entry if entry is not None and entry.owner_id == owner_id else None

    def list_entries(self, owner_id: UUID, local_date: date) -> list[FoodEntry]:
        return sorted(
            (
                entry
                for entry in self._entries.values()
                if entry.owner_id == owner_id and entry.local_date == local_date
            ),
            key=lambda entry: (entry.consumed_at, str(entry.id)),
        )

    def save_entry(self, entry: FoodEntry) -> FoodEntry:
        if self.get_entry(entry.owner_id, entry.id) is None:
            raise KeyError("entry does not exist")
        self._entries[entry.id] = entry
        return entry

    def delete_entry(self, owner_id: UUID, entry_id: UUID) -> bool:
        if self.get_entry(owner_id, entry_id) is None:
            return False
        del self._entries[entry_id]
        return True
