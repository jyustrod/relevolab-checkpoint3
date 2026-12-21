# MVP Automated Verification Log

- **Runtime Environment:** Windows (`win32`), Python `3.11.9`, Waitress `3.0.2`, SQLite (WAL mode + `PRAGMA foreign_keys = ON`), and Chromium `159.0.8154.107` driven by Playwright `1.56.0`. Every test executes against an isolated temporary SQLite database.
- **Initial Full Run (Defect Discovered):** 17 passed, 2 failed (`17/19`). Submitting an invalid affected-workstation count crashed Jinja template re-rendering in `relevolab/templates/new.html` due to an `int` vs `str` session selection comparison. Both HTTP (`T11`) and 390 px mobile browser (`T15`) tests flagged the regression.
- **Fix & Expansion:** Cast `item.id|string` in `new.html` while preserving the user's description on error (`19/19`). Added postponement workflows, expired-session dashboard KPIs, and legacy v0→v1 database migration checks (`23/23`).
- **Final Local Result:** **23 / 23 automated checks passing** (`junit-local.xml`: 13 domain/integration tests, 6 HTTP web-contract tests, 4 Playwright end-to-end & latency tests).
- **Concurrency Proof (`T07`):** Two threads synchronized via `threading.Barrier` race to reserve `F-102` for overlapping sessions. SQLite `BEGIN IMMEDIATE` serializes both writes: exactly 1 succeeds and 1 raises `RuleError`, leaving 1 reservation and 1 `reserved` audit event.
- **Scope Honesty:** Automated browser checks verify specified workflows on synthetic data (System Verification). Real-user usability and time-saving hypotheses remain gated on the U01 moderated pilot protocol.

## Evidence Artifact Index

| File | Objective Evidence |
|---|---|
| `01-acceso.png` | Sign-in screen showing both demo accounts (`docencia`, `coordinacion`) |
| `02-panel.png` | Continuity Board with 1 Critical uncovered incident (`RL-001` Networks Lab) |
| `03-alternativas.png` | Coordinator triage view: `F-101` too small, `F-103` occupied, `F-102` eligible to book |
| `04-historial.png` | Relocated closure with confirmed `F-102` and 4 chronological audit events |
| `05-movil.png` | Responsive Continuity Board at `390×844` mobile viewport (0 px horizontal scroll) |
| `06-latencia.json` | 30 sequential authenticated `GET /` requests (nearest-rank **p95 = 12.633 ms** vs 500 ms limit) |
| `junit-local.xml` | Machine-readable JUnit test report (`tests="23" failures="0" errors="0"`) |
| `07-historial-git.txt`, `08-historial-relevolab.bundle` | Full Git commit trail & portable Git bundle (`git clone 08-historial-relevolab.bundle RelevoLab-history`) |
| `09-sin-alternativas.png` | Overlapping Web Development Workshop with zero free eligible backup rooms |
| `10-aplazamiento.png` | Continuity Board displaying `Aplazada` (Postponed) and 1 active valid reservation (`F-102`) |
| `11-validacion-movil.png` | Mobile `390 px` form validation error preserving user description text |
