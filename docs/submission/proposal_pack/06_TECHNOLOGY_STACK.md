# 06 — Technology Stack

- **Backend:** Python 3.12.16, FastAPI 0.165.0, Pydantic 2.14.4, SQLAlchemy 2.1.9, Alembic 1.20.1, SQLite, HTTPX 0.29.0
- **Agentic AI:** LangGraph 1.2.24, LangChain Core 1.8.5, local Ollama (`http://127.0.0.1:11434`)
- **Local Models:** `qwen2.5:3b`, `qwen2.5:7b`, `qwen2.5vl:3b`, `gemma3:4b`, `models/bge-small`, `models/bge-reranker`, `models/docling`
- **Document & Engineering:** PyMuPDF (`pymupdf 2.2`), Pandas 3.1.2, OpenPyXL 3.1.5, Pint 0.26.2, RapidFuzz 3.14.6, NetworkX 3.7, Rank-BM25 0.2.2, FAISS-CPU 1.16.0, ReportLab 5.1.2
- **Frontend:** React 18.3, TypeScript 5.6, Vite 6.4, Tailwind CSS 3.4, Lucide React
- **Testing:** Pytest 9.2.0, Hypothesis 6.170.27, Vitest 2.1.9, React Testing Library 16.1
- **Target Hardware:** Intel Core i5 (11th Gen), 16 GB RAM, CPU-oriented inference (Arch Linux)
