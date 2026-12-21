# RelevoLab — Teaching Lab Continuity MVP

![Python 3.11](https://img.shields.io/badge/Python-3.11-165944?style=flat-square)
![Tests](https://img.shields.io/badge/Automated%20Tests-23%2F23%20Passing-165944?style=flat-square)
![Latency](https://img.shields.io/badge/Dashboard%20p95-12.6%20ms-165944?style=flat-square)
![Licenses](https://img.shields.io/badge/FOSS%20Dependencies-100%25%20Permissive-165944?style=flat-square)

**UAX Checkpoint 3 · Final Capstone Project**  
*Planning & Management of IT Projects — Bachelor's Degree in Computer Science Engineering (2026/27)*  
**Team:** Javier Yustres · Pablo Lozano · Mario Blanco · Unax Aller

---

## What RelevoLab Solves

Forty-five minutes before the **Networks Lab** session, a power fault disables all workstations in Room `L-201` (24 students, 0 usable PCs). Email only reports the outage; coordinators still need to cross-check class size, timetables, and room occupancy manually under a tight deadline.

**RelevoLab** consolidates incident reporting, deterministic seat-deficit and 60-minute urgency triage, atomic backup-room booking (`SQLite BEGIN IMMEDIATE`), and an immutable audit log into one web workflow—supporting **Relocation**, **Original Room Restoration**, and **Justified Postponement** with **zero double-bookings**.

---

## Deliverable Package (100% Aligned with UAX Checkpoint 3)

| Deliverable | File / Folder | Highlights |
|---|---|---|
| **01 · Complete Project Report** | [`01 - RelevoLab Project Report.pdf`](01%20-%20RelevoLab%20Project%20Report.pdf) | 22 pages covering all 8 required docs: Business Case, SRS & V-Model RTM, Project Plan (WBS, AON CPM, CR-01, EVM, RACI, 5×5 Risks), Logical Architecture (DDD/BCE), Physical Architecture (CAP, RS2, DevOps, FOSS, Go-Live/SLOs), Testing Report, User Guide, AI Tool Usage & Closure. |
| **02 · Architecture & Engineering Diagrams** | [`02 - RelevoLab Architecture & Engineering Diagrams.pdf`](02%20-%20RelevoLab%20Architecture%20%26%20Engineering%20Diagrams.pdf) | 9 vector diagrams (`D01`–`D09`): BCE Layers, Atomic Booking UML Sequence, ERD + State Machine, Physical Deployment + Pilot CP Evolution, V-Model V&V Map, AON CPM + Gantt, 5×5 Risk Matrix, CI/CD Pipeline, and Agentic AI Workflow. |
| **03 · 10-Minute Defense Deck (PDF)** | [`03 - RelevoLab Defense Presentation.pdf`](03%20-%20RelevoLab%20Defense%20Presentation.pdf) | 12 executive 16:9 slides covering Problem/Solution, Planning, Logical & Physical Architecture, Live Demo, QE Evidence, DevOps/FOSS/Go-Live, AI Pipeline, Lessons Learned & Roadmap. |
| **03 · 10-Minute Defense Deck (PPTX)** | [`03 - RelevoLab Defense Presentation.pptx`](03%20-%20RelevoLab%20Defense%20Presentation.pptx) | Editable PowerPoint version of the 12-slide presentation. |
| **04 · Runnable MVP & Tests** | [`RelevoLab/`](RelevoLab/) | Flask 3.1.2 + Waitress 3.0.2 + SQLite (WAL) web application, 23 automated unit/HTTP/concurrency/migration/Playwright tests, and Windows/macOS/Linux launch scripts. |
| **05 · CI/CD Pipeline** | [`.github/workflows/ci.yml`](.github/workflows/ci.yml) | Automated 6-stage GitHub Actions workflow: pinned install, `pip check`, Chromium Playwright E2E, JUnit/evidence upload, and verified commit packaging. |
| **06 · Verification Evidence** | [`Evidence/`](Evidence/) | [`00 - Verification Log.md`](Evidence/00%20-%20Verification%20Log.md), [`junit-local.xml`](Evidence/junit-local.xml) (`23/23` green), [`06-latencia.json`](Evidence/06-latencia.json) (`12.6 ms` p95), browser screenshots (`01`–`11`), and Git history bundle. |

---

## Required 8-Document Coverage Checklist

- [x] **Business Case** — Stakeholder register, Lean waste (*Muda*), weighted alternatives (`4.65/5`), explicit scope exclusions, pilot ROI & U01 gate (*Report §01*)
- [x] **Requirements Specification** — User stories, `UC-01`–`UC-05`, `FR-01`–`FR-06`, ISO/IEC 25010 `NFR-01`–`NFR-04`, boundary analysis & bidirectional V-Model RTM (*Report §02*)
- [x] **Project Plan** — Lifecycle justification, 3-level WBS & dictionary, AON CPM (`19 wd` critical path + float), `CR-01` compression, EVM (`SPI 1.00`, `CPI 0.99`), single-Accountable RACI & 5×5 Risk Matrix (*Report §03*)
- [x] **Logical Architecture Document** — Capability map, DDD bounded contexts, BCE design, ERD (`E0`–`E5`), state machine & UML sequence (*Report §04 & Diagrams D01–D03*)
- [x] **Physical Architecture Document** — 3-node local MVP + CP PostgreSQL pilot topology, ADRs (`ADR-01`–`ADR-04`), CAP Theorem, RS2/GDPR, DevOps CI/CD, 100% permissive FOSS audit & Go-Live SLOs/SEV1 runbook (*Report §05 & Diagrams D04, D08*)
- [x] **Testing Report** — QA/QC strategy, `23/23` test matrix, real defect catch (`17/19 → 23/23`), honest test-strength critique & U01 validation protocol (*Report §06 & Diagram D05*)
- [x] **User Guide** — Cross-platform setup, demo credentials, primary relocation & secondary postponement walkthroughs (*Report §07 & `RelevoLab/README.md`*)
- [x] **AI Tool Usage & Evaluation** — Agentic workflow (OpenAI Codex), human ownership controls, ethical guardrails, closure checklist & 5 lessons learned (*Report §08 & Diagram D09*)

---

## Quick Start (Run the MVP Locally)

> **Note on UI language:** RelevoLab's interface is in Spanish to match local university lab operations (`Europe/Madrid` timezone), while all capstone documentation, diagrams, slides, and guides are delivered in English with exact UI label mappings.

### Windows (PowerShell)
```powershell
cd RelevoLab
powershell -NoProfile -ExecutionPolicy Bypass -File .\Arrancar-demo.ps1 -Fresh
```

### macOS / Linux
```sh
cd RelevoLab
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m relevolab --demo
```

Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** (health check: `/healthz` → `{"status":"ok"}`).

| Role | Username | Demo Password |
|---|---|---|
| Faculty (Reporter) | `docencia` | `AulaDemo2026!` |
| Lab Coordinator | `coordinacion` | `AulaDemo2026!` |

### Run the Automated Test Suite (23 Checks)
```sh
cd RelevoLab
python -m pip install -r requirements-test.txt
python -m playwright install chromium
python -m pytest -ra
```
