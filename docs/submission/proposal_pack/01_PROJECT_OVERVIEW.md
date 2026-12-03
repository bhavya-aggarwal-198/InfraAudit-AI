# 01 — Project Overview

**Project Name:** InfraAudit AI — Multi-Agent Neuro-Symbolic Engineering Intelligence  
**Tagline:** Detect. Challenge. Verify. Explain.  
**Event:** National Highways Authority of India (NHAI) Innovation Hackathon 8.0  

## Problem Statement
NHAI receives Detailed Project Reports (DPRs) spanning thousands of pages of engineering designs, technical schedules, Bills of Quantities (BOQs), cost estimates, and drawings. Manual appraisal is time-consuming and prone to missing cross-document inconsistencies (e.g., conflicting bridge lengths between DPR chapters and Technical Schedules, unit mismatches, BOQ arithmetic errors, or missing schedule fields).

## Solution Summary
InfraAudit AI is a **local-first, neuro-symbolic engineering document auditing platform** that pairs deterministic engineering verification (`Decimal` arithmetic, `Pint` unit conversion, canonical chainage separation, and bounding-box citation checks) with bounded local multi-agent reasoning (LangGraph + Ollama).

## Core Objectives
- Automate structured engineering fact extraction with exact source provenance (document ID, physical PDF page number, bounding box coordinates, and extraction method).
- Validate technical schedules and cross-document consistency without false positives on equivalent units (`12000 mm == 12.0 m`) or distinct measurement types (`overall_bridge_length` vs `span_length`).
- Provide explicit uncertainty (`NOT_EVALUATED` / `INSUFFICIENT_EVIDENCE`) when standards or evidence are missing.
- Keep human NHAI appraisal officers in full control via an interactive review workflow (`APPROVED`, `REJECTED`, `ESCALATED`).
