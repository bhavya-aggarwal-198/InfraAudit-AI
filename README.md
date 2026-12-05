# InfraAudit-AI

**Evidence-first infrastructure intelligence for NHAI DPR review**

[![NHAI Hackathon 8.0](https://img.shields.io/badge/NHAI-Hackathon%208.0-blue)](https://nhai.gov.in/)
[![Architecture](https://img.shields.io/badge/Architecture-Multi--Agent-indigo)](#architecture)
[![Inference](https://img.shields.io/badge/Inference-Local%20Ollama-green)](#model-cascade)
[![Verification](https://img.shields.io/badge/Verification-Measured-orange)](#verified-results)

> InfraAudit-AI does not replace qualified engineers. It extracts evidence, runs applicable deterministic checks, escalates ambiguity selectively, and leaves unsupported or unresolved areas visible for expert review.

## What the system does

Highway DPR packages distribute dimensions, chainages, pavement quantities, component definitions and revisions across drawings and schedules. InfraAudit-AI correlates this evidence before producing review observations.

```mermaid
flowchart LR
    A[Upload DPR PDF] --> B[Validate & hash]
    B --> C[Document understanding]
    C --> D[Native extraction and selective OCR]
    D --> E[Engineering claim ledger]
    E --> F[Scope-aware validation]
    F --> G{Ambiguity or conflict?}
    G -->|No| H[Deterministic evidence gate]
    G -->|Yes| I[Selective local model review]
    I --> J[Critique, re-analysis & reflection]
    J --> H
    H --> K[Verified / unresolved / rejected]
    K --> L[Traceable reviewer report]
```

## Architecture

```mermaid
flowchart TB
    subgraph Intake[Secure intake]
        U[PDF upload] --> V[SHA-256 + validation]
        V --> W[Page type and orientation]
    end

    subgraph Evidence[Shared evidence layer]
        W --> X[Native text and layout]
        X --> Y[Selective OCR and crops]
        Y --> Z[Claims with source coordinates]
    end

    subgraph Verification[Engineering verification]
        Z --> R1[Arithmetic and continuity]
        Z --> R2[Component and side matching]
        Z --> R3[Drawing/schedule consistency]
        Z --> R4[Pavement and quantity scope]
        R1 --> P[Candidate observations]
        R2 --> P
        R3 --> P
        R4 --> P
    end

    subgraph Intelligence[Conditional local intelligence]
        P --> M1[Lightweight reasoning]
        M1 --> M2[Visual verification]
        M2 --> M3[Independent criticism]
        M3 --> M4[Consolidated adjudication]
    end

    subgraph Final[Final evidence contract]
        P --> G[Deterministic final gate]
        M4 --> G
        G --> O[Report with coverage and limitations]
    end
```

### Core implementation

- LangGraph stateful audit workflow
- Pydantic typed facts and findings
- PyMuPDF, layout-aware extraction and RapidOCR
- Decimal-based engineering arithmetic
- Component-, variant-, side-, chainage- and unit-aware matching
- Hybrid BGE retrieval and authenticated standard lookup
- Persistent SSE execution events and audit replay
- React, React Flow, Recharts and PDF.js reviewer console

## Model cascade

```mermaid
flowchart TD
    D[Verified deterministic evidence] --> B{Additional investigation needed?}
    B -->|No| F[Final evidence gate]
    B -->|Yes| Q3[qwen2.5:3b - lightweight reasoning]
    Q3 --> V{Visual evidence required?}
    V -->|Yes| VL[qwen2.5vl:3b - primary visual reader]
    VL --> GM[gemma3:4b - independent verification]
    GM --> C{Disagreement or complex table?}
    C -->|Yes| GV[granite3.2-vision:2b - specialist challenge]
    C -->|No| R[Reflection and rule checks]
    GV --> R
    V -->|No| R
    R --> Q7[qwen2.5:7b - consolidation]
    Q7 --> H{Heavyweight adjudication justified?}
    H -->|Yes| Q9[qwen3.5:9b - Chief Auditor]
    H -->|No| F
    Q9 --> F
```

A model is not an agent. Logical roles can reuse the same loaded model while maintaining separate prompts and execution records. Model agreement is not treated as engineering proof.

## Engineering safeguards

- No arithmetic finding from missing or inconsistent source evidence
- Main carriageway, service road, slip road and connecting road scopes remain separate
- Cross-side and cross-variant facts are not compared as the same component
- Median and shoulder values are excluded from generic MAD outlier floods
- A verified source inconsistency is different from an uncertain extraction
- Critical/Major findings require source evidence and reproducible verification
- Zero findings does not mean zero audit coverage or compliance
- Missing standards produce abstention, not invented clauses

## Verified results

These are measured repository results, not architectural claims.

```mermaid
xychart-beta
    title "Final execution verification"
    x-axis ["Backend tests", "Proof/generalization", "Frontend tests", "Ollama text smoke"]
    y-axis "Passed / successful" 0 --> 70
    bar [68, 29, 8, 6]
```

| Verification | Result |
|---|---:|
| Backend suite | 68/68 passed |
| Proof and generalization suite | 29/29 passed |
| Frontend suite | 8/8 passed |
| Frontend production build | Passed |
| Ruff lint | Passed |
| Ollama text smoke | 6/6 endpoints HTTP 200 |

### Live two-PDF fast audit

- 25 pages processed
- 1,142 facts compared
- 13 source-linked findings retained
- 4 unresolved findings
- 6.752-second wall time
- 10,355.3 MB peak system RAM
- 0 Ollama model calls in Fast mode
- Terminal status: `PARTIAL`

The live result demonstrates bounded execution and honest incomplete-state reporting; it does not establish real-world precision or recall.

### NH-753B verification rerun

- Original schedule + original drawing: `PARTIAL`, 1,433 facts compared, 21 findings
- Original schedule + synthetic drawing: `PARTIAL`, 1,430 facts compared, 21 findings
- The rerun retained source-linked TCS and Trust-Gate observations.
- Independent engineering confirmation of real-document findings remains required.

## Evidence outputs

```text
outputs/final_evaluation/
├── INFRAAUDIT_AI_COMPLETE_EVALUATION.pdf
├── FINAL_TEST_REPORT.md
├── DATASET_INVENTORY.md
├── DOCUMENT_WISE_RESULTS.md
├── MODEL_EVALUATION_REPORT.md
├── ENGINEERING_FINDINGS_REPORT.md
├── REFLECTION_RESULTS.md
├── PERFORMANCE_REPORT.md
├── VERIFICATION_GATES.md
├── SUBMISSION_READINESS.md
└── charts/
```

Machine-readable evidence includes `test_results.json`, `document_results.csv`, `benchmark_results.csv`, `model_results.csv`, `verified_findings.json`, and `gate_results.json`.

## Quick start

```bash
cd InfraAudit-AI
source setup_env.sh

cd backend
/home/bhavya/.venvs/infraaudit/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000

cd ../frontend
npm ci
npm run dev
```

## Verification commands

```bash
make verify-fast
make verify-models
make verify-real
make test-all
make verify
```

Live Ollama requirements:

```bash
ollama list
ollama ps
curl -fsS http://127.0.0.1:11434/api/tags
```

Do not run private PDF audit results against a public deployment without authorisation.

## Honest limitations

- Real-world precision, recall and F1 are **not measurable** without independent expert ground truth.
- Public authentication and authorization are not complete.
- Vision accuracy and real Chief/recursive adjudication need broader controlled validation.
- Remaining real-document candidates require original-page engineering review.
- Controlled cold-cache/warm-cache Deep benchmarking is incomplete.
- InfraAudit-AI is a prototype decision-support system, not an approved engineering authority.

## Repository

- [Backend](backend/)
- [Frontend](frontend/)
- [Engineering rules](backend/app/pipelines/)
- [Agent orchestration](backend/app/workflows/audit_graph.py)
- [Final evaluation outputs](outputs/final_evaluation/)
- [Worklog](docs/WORKLOG.md)

## Team

**High 5 Bits** — NHAI Hackathon 8.0

| Member | Role |
|---|---|
| Bhavya Aggarwal | Team Lead |
| Aman | Team Member |
| Divya | Team Member |
| Naman | Team Member |

## Contact and project

- Repository: <https://github.com/bhavya-aggarwal-198/InfraAudit-AI>
- Hackathon: NHAI Hackathon 8.0
- Location: Local-first infrastructure engineering audit prototype

> If a PDF cannot be meaningfully audited, the defensible response is `UNSUPPORTED`, `PARTIAL` or `FAILED` with diagnostics—not a fabricated clean report.
