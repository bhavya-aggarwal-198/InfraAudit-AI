"""Unit tests for chainage and Pint/Decimal unit normalisation."""

from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.core.exceptions import ValidationError
from app.schemas.common import ChainageType, QuantityType
from app.services.normalization.chainage import chainages_compatible, parse_chainage
from app.services.normalization.units import normalise_quantity


def test_chainage_parsing_variants() -> None:
    c1 = parse_chainage("KM 25+500")
    c2 = parse_chainage("Ch. 25.500 km")
    c3 = parse_chainage("25 km 500 m")

    assert c1 is not None and c2 is not None and c3 is not None
    assert c1.metres_value == Decimal(25500)
    assert c2.metres_value == Decimal(25500)
    assert c3.metres_value == Decimal(25500)
    assert c1.km_value == Decimal("25.5")


def test_existing_vs_proposed_chainage_never_auto_matched() -> None:
    c_existing = parse_chainage("Existing Ch. 25+500")
    c_proposed = parse_chainage("Proposed Ch. 25+500")

    assert c_existing is not None and c_proposed is not None
    assert c_existing.chainage_type == ChainageType.EXISTING
    assert c_proposed.chainage_type == ChainageType.PROPOSED
    assert chainages_compatible(c_existing, c_proposed) is False


def test_unit_equivalence_mm_m_km() -> None:
    v_m, u_m = normalise_quantity("120", "m", QuantityType.OVERALL_BRIDGE_LENGTH)
    v_mm, u_mm = normalise_quantity("120000", "mm", QuantityType.OVERALL_BRIDGE_LENGTH)
    v_km, u_km = normalise_quantity("0.12", "km", QuantityType.OVERALL_BRIDGE_LENGTH)

    assert u_m == u_mm == u_km == "m"
    assert v_m == v_mm == v_km == Decimal(120)


def test_incompatible_unit_raises_validation_error() -> None:
    with pytest.raises(ValidationError):
        normalise_quantity("80", "km/h", QuantityType.OVERALL_BRIDGE_LENGTH)


@given(metres=st.integers(min_value=1, max_value=50000))
def test_property_mm_to_m_round_trip(metres: int) -> None:
    val_m, _ = normalise_quantity(metres, "m", QuantityType.OVERALL_BRIDGE_LENGTH)
    val_mm, _ = normalise_quantity(metres * 1000, "mm", QuantityType.OVERALL_BRIDGE_LENGTH)
    assert val_m == val_mm
