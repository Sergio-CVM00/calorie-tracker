from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

import pytest

from calorie_tracker import (
    Basis,
    MacroValues,
    ManualLabelEvidence,
    MemoryTrackerRepository,
    TrackerService,
)


OWNER = UUID("00000000-0000-0000-0000-000000000001")
NOW = datetime(2026, 7, 27, 10, 30, tzinfo=timezone.utc)


def service() -> TrackerService:
    return TrackerService(MemoryTrackerRepository(), clock=lambda: NOW)


def test_manual_entry_uses_decimals_and_madrid_local_day():
    tracker = service()
    basis = Basis(
        quantity=Decimal("100"),
        unit=" G ",
        nutrition=MacroValues(Decimal("250"), Decimal("20"), Decimal("10"), Decimal("5")),
    )
    evidence = ManualLabelEvidence("Owner label", NOW, "packet front")

    entry = tracker.create_manual_label_entry(
        OWNER,
        name=" Protein bread ",
        quantity=Decimal("150"),
        unit="g",
        basis=basis,
        evidence=evidence,
        consumed_at=datetime(2026, 7, 26, 22, 30, tzinfo=timezone.utc),
    )

    assert entry.name == "Protein bread"
    assert entry.local_date == date(2026, 7, 27)
    assert entry.nutrition.calories == Decimal("375.0")
    assert entry.nutrition.protein_g == Decimal("30.0")
    assert isinstance(entry.nutrition.calories, Decimal)


def test_quantity_update_recalculates_from_unchanged_basis():
    tracker = service()
    basis = Basis(Decimal("100"), "ml", MacroValues(Decimal("50"), None, Decimal("4"), None))
    entry = tracker.create_manual_label_entry(
        OWNER,
        name="Milk",
        quantity=Decimal("200"),
        unit="ML",
        basis=basis,
        evidence=ManualLabelEvidence("Milk label", NOW, "nutrition panel"),
    )

    updated = tracker.update_quantity(OWNER, entry.id, Decimal("300"))

    assert updated.id == entry.id
    assert updated.basis == basis
    assert updated.nutrition == MacroValues(Decimal("150"), None, Decimal("12"), None)
    assert entry.nutrition.calories == Decimal("100")


def test_recalculation_matches_postgres_three_decimal_rounding():
    tracker = service()
    entry = tracker.create_manual_label_entry(
        OWNER,
        name="One-third serving",
        quantity=Decimal("1"),
        unit="unit",
        basis=Basis(
            Decimal("3"),
            "unit",
            MacroValues(Decimal("1"), Decimal("2"), None, None),
        ),
        evidence=ManualLabelEvidence("Package", NOW, "nutrition panel"),
    )

    assert entry.nutrition.calories == Decimal("0.333")
    assert entry.nutrition.protein_g == Decimal("0.667")


def test_domain_normalizes_user_values_to_database_precision():
    tracker = service()

    goal = tracker.set_goal(OWNER, MacroValues(calories=Decimal("2000.1235")))
    entry = tracker.create_manual_label_entry(
        OWNER,
        name="Measured food",
        quantity=Decimal("1.2345"),
        unit="g",
        basis=Basis(
            quantity=Decimal("1.0004"),
            unit="g",
            nutrition=MacroValues(calories=Decimal("10.0004")),
        ),
        evidence=ManualLabelEvidence(
            source_name="Scale and label",
            retrieved_at=NOW,
            reference="Test evidence",
        ),
    )

    assert goal.calories == Decimal("2000.124")
    assert entry.quantity == Decimal("1.235")
    assert entry.basis.quantity == Decimal("1.000")
    assert entry.nutrition.calories == Decimal("12.350")


def test_daily_status_preserves_unknown_macros_and_owner_scope():
    tracker = service()
    tracker.set_goal(
        OWNER,
        MacroValues(Decimal("2000"), Decimal("150"), Decimal("250"), Decimal("70")),
        label="cut",
    )
    entry = tracker.create_manual_label_entry(
        OWNER,
        name="Eggs",
        quantity=Decimal("2"),
        unit="unit",
        basis=Basis(Decimal("1"), "unit", MacroValues(Decimal("70"), Decimal("6"), None, Decimal("5"))),
        evidence=ManualLabelEvidence("Egg carton", NOW, "carton nutrition panel"),
    )

    status = tracker.daily_status(OWNER, date(2026, 7, 27))

    assert status.totals.calories == Decimal("140")
    assert status.totals.carbohydrates_g is None
    assert status.is_complete is False
    assert status.progress.remaining is not None
    assert status.progress.remaining.calories == Decimal("1860")
    assert status.progress.remaining.carbohydrates_g is None
    assert tracker.list_day(uuid4(), date(2026, 7, 27)) == []
    assert tracker.delete_entry(uuid4(), entry.id) is False


def test_invalid_unit_or_quantity_is_rejected():
    tracker = service()
    basis = Basis(Decimal("100"), "g", MacroValues(Decimal("100")))

    with pytest.raises(ValueError, match="unit"):
        tracker.create_manual_label_entry(
            OWNER,
            name="Flour",
            quantity=Decimal("50"),
            unit="ml",
            basis=basis,
            evidence=ManualLabelEvidence("Bag", NOW, "bag nutrition panel"),
        )
    with pytest.raises(ValueError, match="positive"):
        tracker.create_manual_label_entry(
            OWNER,
            name="Flour",
            quantity=Decimal("0"),
            unit="g",
            basis=basis,
            evidence=ManualLabelEvidence("Bag", NOW, "bag nutrition panel"),
        )


def test_manual_label_reference_is_required():
    with pytest.raises(ValueError, match="reference"):
        ManualLabelEvidence("Label", NOW, " ")


def test_manual_label_source_url_must_be_absolute_https():
    with pytest.raises(ValueError, match="HTTPS"):
        ManualLabelEvidence(
            "Label",
            NOW,
            "packet",
            source_url="javascript:alert(1)",
        )
