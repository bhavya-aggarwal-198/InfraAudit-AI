# InfraAudit AI — Project Structure

```text
InfraAudit-AI/
├── backend/
│   ├── app/
│   │   ├── main.py                      # FastAPI application entrypoint
│   │   ├── api/v1/                      # Versioned REST endpoints
│   │   │   ├── health.py                # /health and /models/health
│   │   │   ├── projects.py              # Project CRUD
│   │   │   ├── documents.py             # Document upload, listing, page inspection
│   │   │   ├── audits.py                # Audit execution, status, cancellation
│   │   │   ├── findings.py              # Findings listing, detail, human review
│   │   │   └── reports.py               # Audit report & export (JSON, CSV, PDF)
│   │   ├── core/                        # Config, logging, security, exceptions, lifecycle
│   │   ├── database/                    # SQLAlchemy async/sync engine & session management
│   │   ├── models/                      # SQLAlchemy ORM models
│   │   ├── schemas/                     # Pydantic v2 contracts (facts, findings, API DTOs)
│   │   ├── repositories/                # Database access layer
│   │   ├── services/
│   │   │   ├── extraction/              # PyMuPDF PDF & CSV/XLSX extractors + page cache
│   │   │   ├── normalization/           # Chainage, Pint/Decimal units, semantic quantities
│   │   │   ├── entity_matching/         # Cross-document structure matching
│   │   │   ├── validation/              # Deterministic tolerance & arithmetic checks
│   │   │   ├── llm/                     # Resource-aware Ollama client (Phase 1 health/smoke)
│   │   │   └── reporting/               # JSON, CSV, and ReportLab PDF exporters
│   │   ├── pipelines/
│   │   │   ├── ingestion.py             # End-to-end document ingestion orchestrator
│   │   │   └── consistency.py           # Pipeline A: cross-document consistency
│   │   └── utils/                       # Hashing, safe file paths
│   ├── migrations/                      # Alembic migrations
│   ├── alembic.ini
│   ├── tests/
│   │   ├── unit/                        # Deterministic unit tests
│   │   ├── integration/                 # End-to-end FastAPI & pipeline tests
│   │   └── fixtures/                    # Synthetic DPR generators & test data
│   ├── requirements.txt
│   └── .env.example
├── frontend/                            # React + TypeScript + Vite (Phase 5)
├── data/                                # Local data directories (gitignored)
├── models/                              # Local AI models (gitignored)
├── cache/                               # Extraction & page caches (gitignored)
├── outputs/                             # Generated audit reports (gitignored)
├── logs/                                # Application logs (gitignored)
├── docs/                                # Architecture, plan, structure, progress
├── setup_env.sh                         # Local environment variables
├── .gitignore
└── .geminiignore
```
