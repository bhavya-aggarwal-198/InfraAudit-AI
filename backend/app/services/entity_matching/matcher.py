"""Cross-document engineering entity matching with strict non-false-merge guards."""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from rapidfuzz import fuzz

from app.schemas.common import ChainageType, EntityType
from app.schemas.engineering import CanonicalChainage, EngineeringFactRead
from app.services.normalization.chainage import chainages_compatible


def _norm_code(code: str | None) -> str | None:
    if not code:
        return None
    return re.sub(r"[-_\s]+", "", code.strip().upper())


def _norm_name(name: str) -> str:
    return re.sub(r"\s+", " ", name.strip().lower())


@dataclass
class EntityProfile:
    """Aggregated identity profile for an entity within a single document."""

    document_id: str
    local_entity_id: str
    entity_type: EntityType
    entity_name: str
    structure_code: str | None
    chainage: CanonicalChainage | None
    facts: list[EngineeringFactRead] = field(default_factory=list)


@dataclass
class MatchedEntityGroup:
    """Confidently matched entity across multiple documents."""

    canonical_entity_id: str
    entity_type: EntityType
    display_name: str
    profiles: list[EntityProfile]


def build_document_entity_profiles(facts: list[EngineeringFactRead]) -> list[EntityProfile]:
    """Group facts by (document_id, entity_id) into EntityProfiles."""
    grouped: dict[tuple[str, str], EntityProfile] = {}
    for fact in facts:
        key = (fact.document_id, fact.entity_id)
        if key not in grouped:
            grouped[key] = EntityProfile(
                document_id=fact.document_id,
                local_entity_id=fact.entity_id,
                entity_type=fact.entity_type,
                entity_name=fact.entity_name,
                structure_code=fact.structure_code,
                chainage=fact.chainage,
                facts=[fact],
            )
        else:
            prof = grouped[key]
            prof.facts.append(fact)
            if prof.structure_code is None and fact.structure_code is not None:
                prof.structure_code = fact.structure_code
            if prof.chainage is None and fact.chainage is not None:
                prof.chainage = fact.chainage
    return list(grouped.values())


def entities_match(p1: EntityProfile, p2: EntityProfile) -> tuple[bool, str]:
    """Determine if two EntityProfiles refer to the same physical engineering structure.

    Returns (is_match, reason). Never relies on fuzzy name similarity alone when
    structure codes or chainages conflict.
    """
    if p1.entity_type != p2.entity_type:
        return False, "entity_type_mismatch"

    c1 = _norm_code(p1.structure_code)
    c2 = _norm_code(p2.structure_code)

    # Road segments match by chainage compatibility + optional TCS code
    if p1.entity_type == EntityType.ROAD_SEGMENT:
        if (
            p1.chainage is not None
            and p2.chainage is not None
            and chainages_compatible(p1.chainage, p2.chainage, tolerance_m=Decimal(5))
        ):
            return True, "road_segment_chainage_match"
        return False, "road_segment_chainage_mismatch"

    # Typical Cross Sections match by exact TCS code (e.g., TCS-1 == TCS-1)
    if p1.entity_type == EntityType.TCS:
        if c1 and c2 and c1 == c2:
            return True, "exact_tcs_code_match"
        return False, "tcs_code_mismatch"

    if c1 and c2 and c1 != c2:
        return False, "structure_code_conflict"

    if p1.chainage is not None and p2.chainage is not None:
        if (
            p1.chainage.chainage_type != ChainageType.UNSPECIFIED
            and p2.chainage.chainage_type != ChainageType.UNSPECIFIED
            and p1.chainage.chainage_type != p2.chainage.chainage_type
        ):
            return False, "chainage_type_conflict"

        if not chainages_compatible(p1.chainage, p2.chainage, tolerance_m=Decimal(500)):
            return False, "chainage_location_conflict"

    # Positive evidence required
    if c1 and c2 and c1 == c2:
        return True, "exact_structure_code_match"

    if (
        p1.chainage is not None
        and p2.chainage is not None
        and chainages_compatible(p1.chainage, p2.chainage, tolerance_m=Decimal(25))
    ):
        name_sim = fuzz.token_sort_ratio(_norm_name(p1.entity_name), _norm_name(p2.entity_name))
        if name_sim >= 65:
            return True, f"chainage_and_name_match({name_sim:.0f})"

    if _norm_name(p1.entity_name) == _norm_name(p2.entity_name):
        # Only match by exact name if there is no chainage conflict (already checked above)
        return True, "exact_name_match"

    return False, "insufficient_matching_evidence"


def match_entities_across_documents(facts: list[EngineeringFactRead]) -> list[MatchedEntityGroup]:
    """Cluster EntityProfiles across documents into MatchedEntityGroups."""
    profiles = build_document_entity_profiles(facts)
    groups: list[MatchedEntityGroup] = []

    for profile in profiles:
        placed = False
        for group in groups:
            rep = group.profiles[0]
            if rep.document_id == profile.document_id and rep.local_entity_id == profile.local_entity_id:
                continue
            matched, _ = entities_match(rep, profile)
            if matched:
                group.profiles.append(profile)
                placed = True
                break
        if not placed:
            label = profile.structure_code or profile.entity_name
            groups.append(
                MatchedEntityGroup(
                    canonical_entity_id=f"{profile.entity_type.value}:{label}:{len(groups) + 1}",
                    entity_type=profile.entity_type,
                    display_name=profile.entity_name,
                    profiles=[profile],
                )
            )

    return [g for g in groups if len({p.document_id for p in g.profiles}) >= 2]
