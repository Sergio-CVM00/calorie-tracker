"""Pure nutrition-tracking domain objects and calculations."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import urlparse
from uuid import UUID
from zoneinfo import ZoneInfo


TRACKER_TIMEZONE_NAME = "Europe/Madrid"
TRACKER_TIMEZONE = ZoneInfo(TRACKER_TIMEZONE_NAME)
NUTRITION_PRECISION = Decimal("0.001")


def _quantize(value: Decimal) -> Decimal:
    return value.quantize(NUTRITION_PRECISION, rounding=ROUND_HALF_UP)


def normalize_unit(unit: str) -> str:
    """Return the comparison form for a unit without doing unit conversion."""
    if not isinstance(unit, str):
        raise TypeError("unit must be a string")
    normalized = " ".join(unit.split()).casefold()
    if not normalized:
        raise ValueError("unit is required")
    return normalized


def _require_decimal(value: Decimal, field_name: str, *, positive: bool = False) -> None:
    if not isinstance(value, Decimal):
        raise TypeError(f"{field_name} must be a Decimal")
    if not value.is_finite():
        raise ValueError(f"{field_name} must be finite")
    if positive and value <= Decimal("0"):
        raise ValueError(f"{field_name} must be positive")


def _require_optional_decimal(value: Decimal | None, field_name: str) -> None:
    if value is not None:
        _require_decimal(value, field_name)


def _require_non_negative_nutrition(values: "MacroValues") -> None:
    for field in ("calories", "protein_g", "carbohydrates_g", "fat_g"):
        value = getattr(values, field)
        if value is not None and value < Decimal("0"):
            raise ValueError(f"{field} must not be negative")


@dataclass(frozen=True, slots=True)
class MacroValues:
    """Calories and macros for one quantity of food or one daily total."""

    calories: Decimal
    protein_g: Decimal | None = None
    carbohydrates_g: Decimal | None = None
    fat_g: Decimal | None = None

    def __post_init__(self) -> None:
        for field in ("calories", "protein_g", "carbohydrates_g", "fat_g"):
            value = getattr(self, field)
            if value is None:
                continue
            _require_decimal(value, field)
            object.__setattr__(self, field, _quantize(value))

    @property
    def is_complete(self) -> bool:
        return all(
            value is not None
            for value in (self.protein_g, self.carbohydrates_g, self.fat_g)
        )


@dataclass(frozen=True, slots=True)
class NutritionGoal:
    id: UUID
    owner_id: UUID
    target: MacroValues
    label: str | None
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        _require_non_negative_nutrition(self.target)

    @property
    def calories(self) -> Decimal:
        return self.target.calories

    @property
    def protein_g(self) -> Decimal | None:
        return self.target.protein_g

    @property
    def carbohydrates_g(self) -> Decimal | None:
        return self.target.carbohydrates_g

    @property
    def fat_g(self) -> Decimal | None:
        return self.target.fat_g


@dataclass(frozen=True, slots=True)
class Basis:
    """Attributable nutrition values for a fixed serving basis."""

    quantity: Decimal
    unit: str
    nutrition: MacroValues

    def __post_init__(self) -> None:
        _require_decimal(self.quantity, "basis quantity")
        quantity = _quantize(self.quantity)
        _require_decimal(quantity, "basis quantity", positive=True)
        _require_non_negative_nutrition(self.nutrition)
        object.__setattr__(self, "quantity", quantity)
        object.__setattr__(self, "unit", normalize_unit(self.unit))


@dataclass(frozen=True, slots=True)
class ManualLabelEvidence:
    """The owner-supplied label that made a manual entry attributable."""

    source_name: str
    retrieved_at: datetime
    reference: str
    source_url: str | None = None

    def __post_init__(self) -> None:
        source_name = self.source_name.strip()
        reference = self.reference.strip()
        if not source_name:
            raise ValueError("source_name is required")
        if not reference:
            raise ValueError("reference is required")
        if self.retrieved_at.tzinfo is None:
            raise ValueError("retrieved_at must be timezone-aware")
        if self.source_url:
            parsed_url = urlparse(self.source_url)
            if parsed_url.scheme != "https" or not parsed_url.netloc:
                raise ValueError("source_url must be an absolute HTTPS URL")
        object.__setattr__(self, "source_name", source_name)
        object.__setattr__(self, "reference", reference)


@dataclass(frozen=True, slots=True)
class FoodEntry:
    id: UUID
    owner_id: UUID
    name: str
    consumed_at: datetime
    local_date: date
    quantity: Decimal
    unit: str
    basis: Basis
    nutrition: MacroValues
    evidence: ManualLabelEvidence
    created_at: datetime
    updated_at: datetime

    def __post_init__(self) -> None:
        name = self.name.strip()
        if not name:
            raise ValueError("name is required")
        _require_decimal(self.quantity, "quantity")
        quantity = _quantize(self.quantity)
        _require_decimal(quantity, "quantity", positive=True)
        unit = normalize_unit(self.unit)
        if unit != self.basis.unit:
            raise ValueError("quantity unit must equal basis unit")
        _require_non_negative_nutrition(self.nutrition)
        if self.consumed_at.tzinfo is None:
            raise ValueError("consumed_at must be timezone-aware")
        expected_local_date = self.consumed_at.astimezone(TRACKER_TIMEZONE).date()
        if self.local_date != expected_local_date:
            raise ValueError("local_date must match consumed_at in Europe/Madrid")
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "quantity", quantity)
        object.__setattr__(self, "unit", unit)


@dataclass(frozen=True, slots=True)
class NutritionProgress:
    """The target, consumed value, and remaining value for a single day."""

    goal: MacroValues | None
    consumed: MacroValues
    remaining: MacroValues | None


@dataclass(frozen=True, slots=True)
class DailyStatus:
    local_date: date
    goal: NutritionGoal | None
    entries: tuple[FoodEntry, ...]
    totals: MacroValues
    progress: NutritionProgress
    is_complete: bool


def recalculate_totals(quantity: Decimal, basis: Basis) -> MacroValues:
    """Calculate entry nutrition from immutable source values and quantity."""
    _require_decimal(quantity, "quantity")
    normalized_quantity = _quantize(quantity)
    _require_decimal(normalized_quantity, "quantity", positive=True)
    multiplier = normalized_quantity / basis.quantity

    def scaled(value: Decimal | None) -> Decimal | None:
        if value is None:
            return None
        return (value * multiplier).quantize(
            NUTRITION_PRECISION,
            rounding=ROUND_HALF_UP,
        )

    return MacroValues(
        calories=scaled(basis.nutrition.calories),
        protein_g=scaled(basis.nutrition.protein_g),
        carbohydrates_g=scaled(basis.nutrition.carbohydrates_g),
        fat_g=scaled(basis.nutrition.fat_g),
    )


def total_nutrition(entries: tuple[FoodEntry, ...] | list[FoodEntry]) -> MacroValues:
    """Add daily entry totals, preserving unknown macros as unknown."""
    values = tuple(entries)

    def total(field: str) -> Decimal | None:
        field_values = [getattr(entry.nutrition, field) for entry in values]
        if any(value is None for value in field_values):
            return None
        return sum(field_values, Decimal("0"))

    return MacroValues(
        calories=total("calories") or Decimal("0"),
        protein_g=total("protein_g"),
        carbohydrates_g=total("carbohydrates_g"),
        fat_g=total("fat_g"),
    )


def remaining_nutrition(goal: MacroValues | None, totals: MacroValues) -> MacroValues | None:
    if goal is None:
        return None

    def remaining(target: Decimal | None, consumed: Decimal | None) -> Decimal | None:
        return None if target is None or consumed is None else target - consumed

    return MacroValues(
        calories=goal.calories - totals.calories,
        protein_g=remaining(goal.protein_g, totals.protein_g),
        carbohydrates_g=remaining(goal.carbohydrates_g, totals.carbohydrates_g),
        fat_g=remaining(goal.fat_g, totals.fat_g),
    )
