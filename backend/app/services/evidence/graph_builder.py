"""NetworkX Engineering Entity & Relationship Knowledge Graph builder."""

import itertools
import json
from typing import Any

import networkx as nx

from app.models.orm import DocumentORM, EngineeringFactORM, FindingORM

_ENTITY_NODE_TYPE_MAP = {
    "ROAD_SEGMENT": "RoadSegment",
    "TCS": "TypicalCrossSection",
    "CARRIAGEWAY": "Carriageway",
    "SHOULDER": "Shoulder",
    "MEDIAN": "Median",
    "PAVEMENT_LAYER": "PavementLayer",
    "CULVERT": "Culvert",
    "BRIDGE": "Bridge",
    "BOQ_ITEM": "BOQItem",
    "SCHEDULE_ENTRY": "TechnicalRequirement",
}


def build_project_evidence_graph(
    project_id: str,
    documents: list[DocumentORM],
    facts: list[EngineeringFactORM],
    findings: list[FindingORM],
) -> dict[str, Any]:
    """Build a NetworkX MultiDiGraph linking documents, revisions, entities, measurements, standards, and findings."""
    g = nx.MultiDiGraph()

    docs_by_cat: dict[str, list[DocumentORM]] = {}
    for doc in documents:
        node_type = "Drawing" if "DRAWING" in doc.document_category or "TCS" in doc.document_category else "Document"
        g.add_node(
            f"doc:{doc.id}",
            label=doc.original_filename,
            node_type=node_type,
            category=doc.document_category,
            revision=doc.revision,
            sha256=doc.sha256_hash[:12],
            page_count=doc.page_count,
        )
        rev_node = f"rev:{doc.id}:{doc.revision}"
        g.add_node(rev_node, label=f"{doc.original_filename} ({doc.revision})", node_type="DocumentRevision")
        g.add_edge(rev_node, f"doc:{doc.id}", relation="DEFINED_BY")
        docs_by_cat.setdefault(doc.document_category, []).append(doc)

    # Revision supersession links (list_project_documents is newest-first)
    for cat_docs in docs_by_cat.values():
        if len(cat_docs) > 1:
            ordered = sorted(cat_docs, key=lambda d: d.created_at)
            for older, newer in itertools.pairwise(ordered):
                if older.id != newer.id:
                    g.add_edge(f"doc:{newer.id}", f"doc:{older.id}", relation="SUPERSEDES")

    seen_entities: set[str] = set()
    seen_chainages: set[str] = set()
    by_code_nodes: dict[str, list[str]] = {}

    for fact in facts:
        ent_node = f"ent:{fact.entity_id}"
        mapped_type = _ENTITY_NODE_TYPE_MAP.get(fact.entity_type, "EngineeringEntity")
        if ent_node not in seen_entities:
            seen_entities.add(ent_node)
            g.add_node(
                ent_node,
                label=fact.structure_code or fact.entity_name,
                node_type=mapped_type,
                entity_type=fact.entity_type,
                chainage=fact.chainage_raw,
            )
            if fact.structure_code:
                by_code_nodes.setdefault(fact.structure_code.upper(), []).append(ent_node)

        g.add_edge(f"doc:{fact.document_id}", ent_node, relation="DEFINED_BY")

        if fact.chainage_raw:
            ch_node = f"ch:{fact.chainage_type}:{fact.chainage_raw}"
            if ch_node not in seen_chainages:
                seen_chainages.add(ch_node)
                g.add_node(
                    ch_node,
                    label=f"Ch. {fact.chainage_raw} ({fact.chainage_type})",
                    node_type="Chainage",
                    chainage_m=fact.chainage_m,
                )
            g.add_edge(ent_node, ch_node, relation="LOCATED_AT")

        meas_node = f"meas:{fact.id}"
        g.add_node(
            meas_node,
            label=f"{fact.quantity_type}: {fact.normalised_value} {fact.normalised_unit}",
            node_type="Measurement",
            page_number=fact.page_number,
            source_text=fact.source_text,
        )
        g.add_edge(meas_node, f"doc:{fact.document_id}", relation="MEASURED_IN")
        g.add_edge(ent_node, meas_node, relation="VERIFIED_BY")

    # Cross-document correspondence links between same structure_code nodes
    for nodes in by_code_nodes.values():
        if len(nodes) > 1:
            head = nodes[0]
            for other in nodes[1:]:
                g.add_edge(head, other, relation="CORRESPONDS_TO")

    for finding in findings:
        f_node = f"finding:{finding.id}"
        g.add_node(
            f_node,
            label=finding.title,
            node_type="Finding",
            severity=finding.severity,
            machine_status=finding.machine_status,
            verification_status=getattr(finding, "verification_status", "CONFIRMED_DISCREPANCY"),
            revision_status=getattr(finding, "revision_status", "NEW"),
            human_review_status=finding.human_review_status,
        )
        refs = json.loads(finding.supporting_references_json or "[]")
        for ref in refs:
            doc_id = ref.get("document_id")
            if doc_id and g.has_node(f"doc:{doc_id}"):
                g.add_edge(f_node, f"doc:{doc_id}", relation="SUPPORTED_BY")
        if g.has_node(f"ent:{finding.engineering_entity_id}"):
            g.add_edge(f_node, f"ent:{finding.engineering_entity_id}", relation="CONTRADICTS")
        if finding.applicable_standard:
            std_node = f"std:{finding.applicable_standard}"
            if not g.has_node(std_node):
                g.add_node(std_node, label=finding.applicable_standard, node_type="StandardClause")
            g.add_edge(std_node, f_node, relation="APPLIES_TO")

    nodes = [{"id": n, **attrs} for n, attrs in g.nodes(data=True)]
    edges = [
        {"source": u, "target": v, **attrs}
        for u, v, _, attrs in g.edges(keys=True, data=True)
    ]
    return {
        "project_id": project_id,
        "node_count": g.number_of_nodes(),
        "edge_count": g.number_of_edges(),
        "nodes": nodes,
        "edges": edges,
    }
