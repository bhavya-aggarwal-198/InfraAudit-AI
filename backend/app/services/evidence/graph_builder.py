"""NetworkX Engineering Evidence Graph builder from persisted project records."""

import json
from typing import Any

import networkx as nx

from app.models.orm import DocumentORM, EngineeringFactORM, FindingORM


def build_project_evidence_graph(
    project_id: str,
    documents: list[DocumentORM],
    facts: list[EngineeringFactORM],
    findings: list[FindingORM],
) -> dict[str, Any]:
    """Build a NetworkX graph connecting Documents, Entities, Measurements, and Findings."""
    g = nx.DiGraph()

    for doc in documents:
        g.add_node(
            f"doc:{doc.id}",
            label=doc.original_filename,
            node_type="Document",
            category=doc.document_category,
            revision=doc.revision,
            page_count=doc.page_count,
        )

    seen_entities: set[str] = set()
    for fact in facts:
        ent_node = f"ent:{fact.entity_id}"
        if ent_node not in seen_entities:
            seen_entities.add(ent_node)
            g.add_node(
                ent_node,
                label=fact.structure_code or fact.entity_name,
                node_type="EngineeringEntity",
                entity_type=fact.entity_type,
                chainage=fact.chainage_raw,
            )
        g.add_edge(f"doc:{fact.document_id}", ent_node, relation="DESCRIBES")

        meas_node = f"meas:{fact.id}"
        g.add_node(
            meas_node,
            label=f"{fact.quantity_type}: {fact.normalised_value} {fact.normalised_unit}",
            node_type="Measurement",
            page_number=fact.page_number,
            source_text=fact.source_text,
        )
        g.add_edge(meas_node, f"doc:{fact.document_id}", relation="EXTRACTED_FROM")
        g.add_edge(ent_node, meas_node, relation="HAS_MEASUREMENT")

    for finding in findings:
        f_node = f"finding:{finding.id}"
        g.add_node(
            f_node,
            label=finding.title,
            node_type="Finding",
            severity=finding.severity,
            machine_status=finding.machine_status,
            human_review_status=finding.human_review_status,
        )
        refs = json.loads(finding.supporting_references_json or "[]")
        for ref in refs:
            doc_id = ref.get("document_id")
            if doc_id and g.has_node(f"doc:{doc_id}"):
                g.add_edge(f_node, f"doc:{doc_id}", relation="SUPPORTED_BY")

    nodes = [{"id": n, **attrs} for n, attrs in g.nodes(data=True)]
    edges = [
        {"source": u, "target": v, **attrs}
        for u, v, attrs in g.edges(data=True)
    ]
    return {
        "project_id": project_id,
        "node_count": g.number_of_nodes(),
        "edge_count": g.number_of_edges(),
        "nodes": nodes,
        "edges": edges,
    }
