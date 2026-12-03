"""Canonical highway chainage parsing and comparison."""

import re
from decimal import Decimal, InvalidOperation

from app.schemas.common import ChainageType
from app.schemas.engineering import CanonicalChainage

# Patterns ordered from most specific to more general
_KM_PLUS_M_RE = re.compile(
    r"(?P<prefix>(?:existing|proposed|design)\s+)?(?:ch\.?|chainage|km)?\s*"
    r"(?P<km>\d{1,4})\s*\+\s*(?P<m>\d{1,3}(?:\.\d+)?)\s*(?:km|m)?",
    re.IGNORECASE,
)

_KM_WORDS_M_RE = re.compile(
    r"(?P<prefix>(?:existing|proposed|design)\s+)?(?:ch\.?|chainage)?\s*"
    r"(?P<km>\d{1,4})\s*km\s*(?P<m>\d{1,3}(?:\.\d+)?)\s*m\b",
    re.IGNORECASE,
)

_DECIMAL_KM_RE = re.compile(
    r"(?P<prefix>(?:existing|proposed|design)\s+)?(?:ch\.?|chainage)\s*"
    r"(?P<km>\d{1,4}\.\d+)\s*(?:km)?\b",
    re.IGNORECASE,
)


def infer_chainage_type(context_text: str) -> ChainageType:
    """Infer whether a chainage refers to existing, proposed, or design alignment."""
    lower = context_text.lower()
    if "existing" in lower:
        return ChainageType.EXISTING
    if "proposed" in lower:
        return ChainageType.PROPOSED
    if "design" in lower:
        return ChainageType.DESIGN
    return ChainageType.UNSPECIFIED


def parse_chainage(text: str, context_text: str | None = None) -> CanonicalChainage | None:
    """Parse a highway chainage string into canonical km and metres using Decimal."""
    if not text or not text.strip():
        return None

    match = _KM_WORDS_M_RE.search(text)
    if match:
        km_part = Decimal(match.group("km"))
        m_part = Decimal(match.group("m"))
        total_m = (km_part * Decimal(1000)) + m_part
        total_km = total_m / Decimal(1000)
        ctype = infer_chainage_type(match.group("prefix") or (context_text or text))
        return CanonicalChainage(
            raw_text=match.group(0).strip(),
            chainage_type=ctype,
            km_value=total_km.quantize(Decimal("0.000001")).normalize(),
            metres_value=total_m.quantize(Decimal("0.001")).normalize(),
        )

    match = _KM_PLUS_M_RE.search(text)
    if match:
        km_part = Decimal(match.group("km"))
        m_part = Decimal(match.group("m"))
        total_m = (km_part * Decimal(1000)) + m_part
        total_km = total_m / Decimal(1000)
        ctype = infer_chainage_type(match.group("prefix") or (context_text or text))
        return CanonicalChainage(
            raw_text=match.group(0).strip(),
            chainage_type=ctype,
            km_value=total_km.quantize(Decimal("0.000001")).normalize(),
            metres_value=total_m.quantize(Decimal("0.001")).normalize(),
        )

    match = _DECIMAL_KM_RE.search(text)
    if match:
        try:
            total_km = Decimal(match.group("km"))
        except InvalidOperation:
            return None
        total_m = total_km * Decimal(1000)
        ctype = infer_chainage_type(match.group("prefix") or (context_text or text))
        return CanonicalChainage(
            raw_text=match.group(0).strip(),
            chainage_type=ctype,
            km_value=total_km.quantize(Decimal("0.000001")).normalize(),
            metres_value=total_m.quantize(Decimal("0.001")).normalize(),
        )

    return None


def chainages_compatible(
    c1: CanonicalChainage | None,
    c2: CanonicalChainage | None,
    tolerance_m: Decimal = Decimal(10),
) -> bool:
    """Return True if two chainages refer to the same location within tolerance.

    Explicitly refuses to auto-match distinct chainage types (e.g., existing vs proposed).
    """
    if c1 is None or c2 is None:
        return False

    if (
        c1.chainage_type != ChainageType.UNSPECIFIED
        and c2.chainage_type != ChainageType.UNSPECIFIED
        and c1.chainage_type != c2.chainage_type
    ):
        return False

    return abs(c1.metres_value - c2.metres_value) <= tolerance_m
