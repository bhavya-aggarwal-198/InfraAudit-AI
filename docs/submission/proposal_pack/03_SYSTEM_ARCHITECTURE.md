# 03 — System Architecture

InfraAudit AI follows a **local-first neuro-symbolic architecture**: untrusted document content is parsed into structured facts with exact provenance, processed through deterministic validation pipelines and a bounded LangGraph reflection/critic/verifier workflow, and presented in a React appraisal console.

```mermaid
flowchart TD
    Officer["NHAI Appraisal Officer"] --> UI["React + Vite + Tailwind Console"]
    UI -->|REST /api/v1| API["FastAPI Backend (127.0.0.1:8000)"]

    API --> Ingest["Ingestion Pipeline (PyMuPDF + Pandas/OpenPyXL + Page Cache)"]
    Ingest --> Norm["Chainage & Pint/Decimal Normaliser"]
    Norm --> DB["SQLite + Alembic"]

    API --> Graph["LangGraph Audit Workflow"]
    Graph --> Pipelines["Consistency, Geometry, Completeness, Anomaly, Financial"]
    Pipelines --> Reflect["Reflection (Qwen 7B / Deterministic)"]
    Reflect --> Critic["Independent Critic (Gemma 3 4B / Deterministic)"]
    Critic --> Verifier["Deterministic Evidence Verifier"]
    Verifier --> DB

    DB --> EvGraph["NetworkX Evidence Graph API"]
    DB --> Export["JSON / CSV / PDF / XLSX Exporter"]
    API --> RAG["Hybrid Standards RAG (BM25 + BGE-Small/FAISS)"]
```
