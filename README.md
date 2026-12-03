# InfraAudit AI

**Multi-Agent Neuro-Symbolic Engineering Intelligence**  
*Detect. Challenge. Verify. Explain.*

InfraAudit AI is a local-first, explainable engineering document auditing platform built for the **National Highways Authority of India (NHAI) Innovation Hackathon 8.0**. It validates Detailed Project Reports (DPRs), technical schedules, Bills of Quantities (BOQs), and engineering drawings using deterministic verification paired with bounded local LLM reasoning.

> **Disclaimer:** InfraAudit AI is an engineering decision-support tool. It never acts as an autonomous engineering approval authority; human appraisal officers remain responsible for all final engineering decisions.

## Key Capabilities

- **Local-First Architecture:** Zero external APIs or telemetry; runs on CPU-oriented hardware (Intel Core i5 11th Gen, 16 GB RAM) using local Ollama models (`qwen2.5:3b`, `qwen2.5:7b`, `qwen2.5vl:3b`, `gemma3:4b`), Docling, PyMuPDF, BGE-Small, and BGE-Reranker.
- **Provenance-First Extraction:** Every extracted engineering fact retains document ID, original filename, physical PDF page number, printed page label, bounding box coordinates, original text, original value/unit, and normalised value/unit.
- **Neuro-Symbolic Validation:** Deterministic `Decimal` arithmetic, `Pint` unit conversions, and chainage normalisation (`existing` vs `proposed` vs `design` kept strictly separate) paired with multi-agent reflection and independent criticism.

## Quick Start

1. Load environment variables:
   ```bash
   source setup_env.sh
   ```
2. Run the backend (using the configured Python 3.12 virtual environment):
   ```bash
   cd backend
   /home/bhavya/.venvs/infraaudit/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Run tests:
   ```bash
   cd backend
   /home/bhavya/.venvs/infraaudit/bin/pytest
   ```

## Documentation

- [Implementation Plan](docs/IMPLEMENTATION_PLAN.md)
- [System Architecture](docs/ARCHITECTURE.md)
- [Project Structure](docs/PROJECT_STRUCTURE.md)
- [Progress Log](docs/PROGRESS.md)

# InfraAudit-AI
