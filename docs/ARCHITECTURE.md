# InfraAudit AI — System Architecture

## 1. High-Level Neuro-Symbolic Architecture

InfraAudit AI separates **untrusted document parsing & language understanding** from **deterministic engineering verification & evidence gating**.

```mermaid
flowchart TD
    User["NHAI Appraisal Officer"] -->|Upload DPRs & Review| UI["React Engineering Console"]
    UI -->|REST + SSE| API["FastAPI Backend (/api/v1)"]

    subgraph Ingestion["Document Intelligence Layer"]
        API --> Ingest["Ingestion & SHA-256 Dedup"]
        Ingest --> PyMuPDF["PyMuPDF Native Extractor"]
        Ingest --> Docling["Docling Layout & Tables"]
        Ingest --> OCR["RapidOCR / Tesseract"]
        Ingest --> Tabular["Pandas / OpenPyXL (CSV/XLSX)"]
    end

    subgraph Normalisation["Canonical Engineering Layer"]
        PyMuPDF & Docling & OCR & Tabular --> Norm["Chainage & Pint/Decimal Normaliser"]
        Norm --> Matcher["Entity Matcher & Evidence Graph (NetworkX)"]
    end

    subgraph Validation["Validation & Agentic Layer"]
        Matcher --> Pipelines["7 Validation Pipelines (A-G)"]
        Pipelines --> Graph["LangGraph Orchestrator (Phase 2+)"]
        Graph --> LLM["Local Model Manager (Ollama 127.0.0.1:11434)"]
        Graph --> Verifier["Deterministic Evidence Verifier"]
    end

    subgraph Persistence["Local Persistence"]
        Verifier --> DB["SQLite + Alembic"]
        Verifier --> Reports["Report Exporter (JSON / CSV / PDF / XLSX)"]
    end
```

## 2. Phase 1 Vertical Slice Data Flow

```mermaid
sequenceDiagram
    participant C as Client / Officer
    participant API as FastAPI (/api/v1)
    participant ING as Ingestion Service
    participant NORM as Normaliser
    participant MATCH as Entity Matcher
    participant CONS as Consistency Pipeline
    participant DB as SQLite DB

    C->>API: POST /projects/{id}/documents (PDF 1 & PDF 2)
    API->>ING: Validate, SHA-256 hash, save safely
    ING->>ING: Extract pages, text blocks & bounding boxes (PyMuPDF)
    ING->>NORM: Parse chainages, units (Pint/Decimal), semantic quantities
    NORM->>DB: Persist Document, DocumentPage, EngineeringFact
    C->>API: POST /projects/{id}/audits
    API->>MATCH: Match entities across documents (type + ID + chainage)
    MATCH->>CONS: Compare equivalent quantities on matched entities
    CONS->>DB: Persist verified Finding records with SourceReferences
    C->>API: GET /audits/{id}/findings & /report
    API-->>C: Return traceable findings & downloadable report
```

## 3. Bounding Box Coordinate System

All PDF bounding boxes use a consistent coordinate system:
- `coordinate_system`: `"pdf_points_top_left"`
- `x0, y0`: Top-left corner in PDF points (1/72 inch) relative to the uncropped page media box after rotation handling.
- `x1, y1`: Bottom-right corner in PDF points.
- `page_width`, `page_height`: Page dimensions in PDF points.
- `rotation`: Page rotation in degrees (`0`, `90`, `180`, `270`).

## 4. Resource-Aware Model Management (Local CPU / 16 GB RAM)

- Single-flight semaphore (`MAX_CONCURRENT_LLM_CALLS = 1`) prevents RAM exhaustion.
- Lazy loading ensures FastAPI startup and deterministic unit tests never load heavy weights.
- Page-level disk cache keyed by `(sha256_hash, page_number, extraction_config_hash)` avoids redundant extraction.
