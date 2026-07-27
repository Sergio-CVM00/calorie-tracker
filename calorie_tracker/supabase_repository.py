"""Supabase PostgREST implementation of the tracker persistence boundary."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping
from uuid import UUID

import httpx

from .domain import (
    Basis,
    FoodEntry,
    MacroValues,
    ManualLabelEvidence,
    NutritionGoal,
    TRACKER_TIMEZONE_NAME,
)


class SupabaseRepositoryError(RuntimeError):
    """A Supabase response could not be used safely by the repository."""


class SupabaseTrackerRepository:
    """Owner-scoped tracker storage backed by Supabase's PostgREST endpoint.

    The caller supplies a verified user's access token.  This adapter intentionally
    uses that token with the publishable key, so Row Level Security remains the
    authorization boundary for every request.
    """

    def __init__(
        self,
        supabase_url: str,
        publishable_key: str,
        access_token: str,
        client: httpx.Client,
    ) -> None:
        if not supabase_url.strip():
            raise ValueError("supabase_url is required")
        if not publishable_key.strip():
            raise ValueError("publishable_key is required")
        if not access_token.strip():
            raise ValueError("access_token is required")

        self._base_url = supabase_url.rstrip("/") + "/rest/v1"
        self._client = client
        self._headers = {
            "apikey": publishable_key,
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/json",
        }

    def get_goal(self, owner_id: UUID) -> NutritionGoal | None:
        rows = self._get_rows(
            "nutrition_goals",
            {
                "owner_id": self._equals(owner_id),
                "active_until": "is.null",
                "order": "updated_at.desc",
                "limit": "1",
            },
        )
        return None if not rows else self._goal_from_row(rows[0])

    def save_goal(self, goal: NutritionGoal) -> NutritionGoal:
        updated = self._request_rows(
            "PATCH",
            "nutrition_goals",
            params={
                "id": self._equals(goal.id),
                "owner_id": self._equals(goal.owner_id),
            },
            json=self._goal_payload(goal, include_identity=False),
        )
        if updated:
            return self._exactly_one(updated, self._goal_from_row)

        created = self._request_rows(
            "POST",
            "nutrition_goals",
            json=self._goal_payload(goal, include_identity=True),
        )
        return self._exactly_one(created, self._goal_from_row)

    def create_entry(self, entry: FoodEntry) -> FoodEntry:
        rows = self._request_rows(
            "POST", "food_entries", json=self._entry_payload(entry)
        )
        return self._exactly_one(rows, self._entry_from_row)

    def get_entry(self, owner_id: UUID, entry_id: UUID) -> FoodEntry | None:
        rows = self._get_rows(
            "food_entries",
            {
                "id": self._equals(entry_id),
                "owner_id": self._equals(owner_id),
                "limit": "1",
            },
        )
        return None if not rows else self._entry_from_row(rows[0])

    def list_entries(self, owner_id: UUID, local_date: date) -> list[FoodEntry]:
        rows = self._get_rows(
            "food_entries",
            {
                "owner_id": self._equals(owner_id),
                "local_date": self._equals(local_date.isoformat()),
                "order": "consumed_at.asc,id.asc",
            },
        )
        return [self._entry_from_row(row) for row in rows]

    def save_entry(self, entry: FoodEntry) -> FoodEntry:
        # Nutrition totals are database-derived.  Sending only quantity makes the
        # trigger the sole authority for recalculating immutable-basis entries.
        rows = self._request_rows(
            "PATCH",
            "food_entries",
            params={
                "id": self._equals(entry.id),
                "owner_id": self._equals(entry.owner_id),
            },
            json={"quantity": self._decimal_string(entry.quantity)},
        )
        if not rows:
            raise KeyError("entry does not exist")
        return self._exactly_one(rows, self._entry_from_row)

    def delete_entry(self, owner_id: UUID, entry_id: UUID) -> bool:
        rows = self._request_rows(
            "DELETE",
            "food_entries",
            params={
                "id": self._equals(entry_id),
                "owner_id": self._equals(owner_id),
            },
        )
        if len(rows) > 1:
            raise SupabaseRepositoryError("unexpected number of deleted entries")
        return bool(rows)

    def _get_rows(self, table: str, params: Mapping[str, str]) -> list[Mapping[str, Any]]:
        return self._request_rows("GET", table, params=params)

    def _request_rows(
        self,
        method: str,
        table: str,
        *,
        params: Mapping[str, str] | None = None,
        json: Mapping[str, Any] | None = None,
    ) -> list[Mapping[str, Any]]:
        headers = {**self._headers, "Prefer": "return=representation"}
        try:
            response = self._client.request(
                method,
                f"{self._base_url}/{table}",
                params=params,
                json=json,
                headers=headers,
            )
        except httpx.HTTPError as error:
            raise SupabaseRepositoryError("Supabase request failed") from error

        if not response.is_success:
            raise SupabaseRepositoryError(
                f"Supabase request failed with status {response.status_code}"
            )
        try:
            payload = response.json()
        except (ValueError, TypeError) as error:
            raise SupabaseRepositoryError("Supabase returned invalid JSON") from error

        if not isinstance(payload, list) or not all(
            isinstance(row, Mapping) for row in payload
        ):
            raise SupabaseRepositoryError("Supabase returned malformed rows")
        return payload

    @staticmethod
    def _equals(value: UUID | str) -> str:
        return f"eq.{value}"

    @staticmethod
    def _exactly_one(rows: list[Mapping[str, Any]], mapper: Any) -> Any:
        if len(rows) != 1:
            raise SupabaseRepositoryError("unexpected number of returned rows")
        return mapper(rows[0])

    @staticmethod
    def _goal_payload(goal: NutritionGoal, *, include_identity: bool) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "label": goal.label,
            "calories": SupabaseTrackerRepository._decimal_string(
                goal.target.calories
            ),
            "protein_g": SupabaseTrackerRepository._optional_decimal(goal.target.protein_g),
            "carbohydrates_g": SupabaseTrackerRepository._optional_decimal(
                goal.target.carbohydrates_g
            ),
            "fat_g": SupabaseTrackerRepository._optional_decimal(goal.target.fat_g),
            "timezone": TRACKER_TIMEZONE_NAME,
        }
        if include_identity:
            payload = {"id": str(goal.id), "owner_id": str(goal.owner_id), **payload}
        return payload

    @staticmethod
    def _entry_payload(entry: FoodEntry) -> dict[str, Any]:
        return {
            "id": str(entry.id),
            "owner_id": str(entry.owner_id),
            "name": entry.name,
            "consumed_at": entry.consumed_at.isoformat(),
            "local_date": entry.local_date.isoformat(),
            "quantity": SupabaseTrackerRepository._decimal_string(entry.quantity),
            "unit": entry.unit,
            "basis_quantity": SupabaseTrackerRepository._decimal_string(
                entry.basis.quantity
            ),
            "basis_unit": entry.basis.unit,
            "calories_per_basis": SupabaseTrackerRepository._decimal_string(
                entry.basis.nutrition.calories
            ),
            "protein_g_per_basis": SupabaseTrackerRepository._optional_decimal(
                entry.basis.nutrition.protein_g
            ),
            "carbohydrates_g_per_basis": SupabaseTrackerRepository._optional_decimal(
                entry.basis.nutrition.carbohydrates_g
            ),
            "fat_g_per_basis": SupabaseTrackerRepository._optional_decimal(
                entry.basis.nutrition.fat_g
            ),
            "source_type": "user_label",
            "source_name": entry.evidence.source_name,
            "source_url": entry.evidence.source_url,
            "source_reference": entry.evidence.reference,
            "source_retrieved_at": entry.evidence.retrieved_at.isoformat(),
        }

    @staticmethod
    def _optional_decimal(value: Decimal | None) -> str | None:
        return (
            None
            if value is None
            else SupabaseTrackerRepository._decimal_string(value)
        )

    @staticmethod
    def _decimal_string(value: Decimal) -> str:
        return format(value.normalize(), "f")

    @classmethod
    def _goal_from_row(cls, row: Mapping[str, Any]) -> NutritionGoal:
        try:
            if cls._string(row, "timezone") != TRACKER_TIMEZONE_NAME:
                raise ValueError("unsupported nutrition goal timezone")
            return NutritionGoal(
                id=UUID(str(row["id"])),
                owner_id=UUID(str(row["owner_id"])),
                target=MacroValues(
                    calories=cls._decimal(row, "calories"),
                    protein_g=cls._optional_row_decimal(row, "protein_g"),
                    carbohydrates_g=cls._optional_row_decimal(row, "carbohydrates_g"),
                    fat_g=cls._optional_row_decimal(row, "fat_g"),
                ),
                label=cls._optional_string(row, "label"),
                created_at=cls._datetime(row, "created_at"),
                updated_at=cls._datetime(row, "updated_at"),
            )
        except (KeyError, TypeError, ValueError, InvalidOperation) as error:
            raise SupabaseRepositoryError("Supabase returned a malformed goal") from error

    @classmethod
    def _entry_from_row(cls, row: Mapping[str, Any]) -> FoodEntry:
        try:
            if row["source_type"] != "user_label":
                raise ValueError("unsupported food entry source type")
            basis = Basis(
                quantity=cls._decimal(row, "basis_quantity"),
                unit=cls._string(row, "basis_unit"),
                nutrition=MacroValues(
                    calories=cls._decimal(row, "calories_per_basis"),
                    protein_g=cls._optional_row_decimal(row, "protein_g_per_basis"),
                    carbohydrates_g=cls._optional_row_decimal(
                        row, "carbohydrates_g_per_basis"
                    ),
                    fat_g=cls._optional_row_decimal(row, "fat_g_per_basis"),
                ),
            )
            return FoodEntry(
                id=UUID(str(row["id"])),
                owner_id=UUID(str(row["owner_id"])),
                name=cls._string(row, "name"),
                consumed_at=cls._datetime(row, "consumed_at"),
                local_date=date.fromisoformat(cls._string(row, "local_date")),
                quantity=cls._decimal(row, "quantity"),
                unit=cls._string(row, "unit"),
                basis=basis,
                nutrition=MacroValues(
                    calories=cls._decimal(row, "calories"),
                    protein_g=cls._optional_row_decimal(row, "protein_g"),
                    carbohydrates_g=cls._optional_row_decimal(row, "carbohydrates_g"),
                    fat_g=cls._optional_row_decimal(row, "fat_g"),
                ),
                evidence=ManualLabelEvidence(
                    source_name=cls._string(row, "source_name"),
                    source_url=cls._optional_string(row, "source_url"),
                    reference=cls._string(row, "source_reference"),
                    retrieved_at=cls._datetime(row, "source_retrieved_at"),
                ),
                created_at=cls._datetime(row, "created_at"),
                updated_at=cls._datetime(row, "updated_at"),
            )
        except (KeyError, TypeError, ValueError, InvalidOperation) as error:
            raise SupabaseRepositoryError("Supabase returned a malformed food entry") from error

    @staticmethod
    def _decimal(row: Mapping[str, Any], field: str) -> Decimal:
        value = row[field]
        if value is None or isinstance(value, bool):
            raise ValueError(f"{field} is not a decimal")
        return Decimal(str(value))

    @classmethod
    def _optional_row_decimal(
        cls, row: Mapping[str, Any], field: str
    ) -> Decimal | None:
        return None if row[field] is None else cls._decimal(row, field)

    @staticmethod
    def _string(row: Mapping[str, Any], field: str) -> str:
        value = row[field]
        if not isinstance(value, str):
            raise ValueError(f"{field} is not a string")
        return value

    @classmethod
    def _optional_string(cls, row: Mapping[str, Any], field: str) -> str | None:
        return None if row[field] is None else cls._string(row, field)

    @classmethod
    def _datetime(cls, row: Mapping[str, Any], field: str) -> datetime:
        value = datetime.fromisoformat(cls._string(row, field))
        if value.tzinfo is None:
            raise ValueError(f"{field} is not timezone-aware")
        return value
