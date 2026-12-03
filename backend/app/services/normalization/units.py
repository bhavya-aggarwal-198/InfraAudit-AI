"""Deterministic engineering unit normalisation using Pint and Decimal."""

from decimal import Decimal, InvalidOperation

import pint

from app.core.exceptions import ValidationError
from app.schemas.common import QuantityType

_UREG = pint.UnitRegistry()

_UNIT_ALIASES: dict[str, str] = {
    "m": "meter",
    "mtr": "meter",
    "mtrs": "meter",
    "meter": "meter",
    "meters": "meter",
    "metre": "meter",
    "metres": "meter",
    "mm": "millimeter",
    "millimeter": "millimeter",
    "millimeters": "millimeter",
    "millimetre": "millimeter",
    "millimetres": "millimeter",
    "cm": "centimeter",
    "km": "kilometer",
    "kms": "kilometer",
    "kilometer": "kilometer",
    "kilometers": "kilometer",
    "kilometre": "kilometer",
    "kilometres": "kilometer",
    "km/h": "kilometer / hour",
    "kmph": "kilometer / hour",
    "kph": "kilometer / hour",
    "%": "percent",
    "percent": "percent",
    "lanes": "count",
    "lane": "count",
    "nos": "count",
    "no": "count",
    "count": "count",
    "": "count",
}

_CANONICAL_TARGET_UNIT: dict[QuantityType, str] = {
    QuantityType.OVERALL_BRIDGE_LENGTH: "m",
    QuantityType.SPAN_LENGTH: "m",
    QuantityType.EFFECTIVE_LENGTH: "m",
    QuantityType.DECK_WIDTH: "m",
    QuantityType.CARRIAGEWAY_WIDTH: "m",
    QuantityType.MEDIAN_WIDTH: "m",
    QuantityType.PAVED_SHOULDER_WIDTH: "m",
    QuantityType.EARTHEN_SHOULDER_WIDTH: "m",
    QuantityType.SERVICE_ROAD_WIDTH: "m",
    QuantityType.SLIP_ROAD_WIDTH: "m",
    QuantityType.CONNECTING_ROAD_WIDTH: "m",
    QuantityType.CONNECTING_ROAD_PRESENT: "count",
    QuantityType.BC_THICKNESS: "mm",
    QuantityType.DBM_THICKNESS: "mm",
    QuantityType.WMM_THICKNESS: "mm",
    QuantityType.GSB_THICKNESS: "mm",
    QuantityType.SUBGRADE_THICKNESS: "mm",
    QuantityType.SEGMENT_START_M: "m",
    QuantityType.SEGMENT_END_M: "m",
    QuantityType.SEGMENT_LENGTH: "m",
    QuantityType.CULVERT_SPAN: "m",
    QuantityType.CHAINAGE_LOCATION: "m",
    QuantityType.CAMBER_PERCENT: "%",
    QuantityType.EFFECTIVE_CBR_PERCENT: "%",
    QuantityType.DESIGN_SPEED: "km/h",
    QuantityType.LANE_COUNT: "count",
}


def normalise_unit_symbol(raw_unit: str) -> str:
    cleaned = raw_unit.strip().lower().rstrip(".")
    return _UNIT_ALIASES.get(cleaned, cleaned)


def normalise_quantity(
    raw_value: str | Decimal | float,
    raw_unit: str,
    quantity_type: QuantityType,
) -> tuple[Decimal, str]:
    """Convert a raw engineering measurement to canonical Decimal value and unit."""
    try:
        dec_val = Decimal(str(raw_value).replace(",", "").strip())
    except InvalidOperation as exc:
        raise ValidationError(f"Invalid numeric value '{raw_value}' for {quantity_type}.") from exc

    target_unit = _CANONICAL_TARGET_UNIT[quantity_type]
    if target_unit == "count":
        return dec_val.normalize(), "count"
    if target_unit == "%":
        return dec_val.normalize(), "%"

    src_pint_name = normalise_unit_symbol(raw_unit)
    if src_pint_name == "count" and target_unit == "m":
        # Default bare length numbers only when explicitly typed as length? No, require unit if ambiguous,
        # but if unit was omitted, caller should pass explicit unit.
        raise ValidationError(f"Missing length unit for {quantity_type} value '{raw_value}'.")

    dst_pint_name = normalise_unit_symbol(target_unit)
    try:
        factor_q = (1 * _UREG(src_pint_name)).to(_UREG(dst_pint_name))
        factor_dec = Decimal(str(factor_q.magnitude))
    except Exception as exc:
        raise ValidationError(
            f"Incompatible unit '{raw_unit}' for {quantity_type} (expected {target_unit})."
        ) from exc

    normalised = (dec_val * factor_dec).quantize(Decimal("0.0001")).normalize()
    return normalised, target_unit
