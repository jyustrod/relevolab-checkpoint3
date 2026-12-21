# RelevoLab — Runnable MVP Source Code

Minimal, transactional web MVP for teaching laboratory continuity. Faculty report hardware outages tied to a scheduled practical session; Lab Coordination evaluates seat deficits and urgency, reserves an eligible backup room atomically, and records an immutable audit trail.

## Run Locally

Requires **Python 3.11**. Initial dependency installation requires PyPI access. The WSGI server (`Waitress`) binds strictly to loopback (`127.0.0.1`).

### Windows (PowerShell)
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\Arrancar-demo.ps1 -Fresh
```
- `-Fresh` seeds a clean SQLite database with session times relative to startup (without deleting prior databases).
- Omit `-Fresh` to reuse the default persistent database, or set `RELEVOLAB_DB` to a custom file path.
- Use `-Port 8010` if port `8000` is occupied.

### macOS / Linux
```sh
python3.11 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m relevolab --demo
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000) and stop with `Ctrl+C`. Verify health via `GET /healthz`.

| Role | Username | Demo Password |
|---|---|---|
| Faculty (Reporter) | `docencia` | `AulaDemo2026!` |
| Lab Coordinator | `coordinacion` | `AulaDemo2026!` |

## Demo Walkthroughs (UI in Spanish with English Translations)

### 1. Primary Scenario — Relocation (`Networks Lab → Flex Room F-102`)
1. Sign in as `docencia`. Click **Comunicar incidencia** (*Report Incident*), choose **Práctica de Redes** (*Networks Lab*) and **Aula inoperativa** (*Room Inoperable*), enter a description (`≥ 12` chars), and submit.
2. Sign out and sign in as `coordinacion`. Open `RL-001` and click **Iniciar revisión** (*Start Review*).
3. Observe `Aula flexible 101` rejected for capacity (`16` seats) and `Aula flexible 103` blocked as busy. Click **Reservar** on **Aula flexible 102** (`28` seats).
4. Select **Sesión trasladada** (*Session Relocated*), add a closing note (`≥ 12` chars), and click **Resolver incidencia**. Verify `4` chronological audit events and `Aula flexible 102` on the board.

### 2. Secondary Scenario — Postponement (No Eligible Backup Room)
With Networks Lab holding `F-102`, report **Aula inoperativa** for the overlapping **Taller de Desarrollo Web** (*Web Development Workshop*). Start review: `F-101` is too small and both `F-102` and `F-103` are occupied. Select **Sesión aplazada** (*Session Postponed*) with a reason—the board displays **Aplazada** while keeping the active booking for Networks Lab intact.

## Automated Verification Suite (28 Tests)

```sh
python -m pip install -r requirements-test.txt
python -m playwright install chromium
python -m pytest -ra
```

- Set `RELEVOLAB_BROWSER=chrome` to reuse a locally installed Chrome browser.
- Set `RELEVOLAB_EVIDENCE=evidence` and add `--junitxml=evidence/junit-local.xml` to regenerate screenshots, p95 latency JSON, and JUnit XML.

| Path | Responsibility |
|---|---|
| `relevolab/__init__.py` | HTTP routes (`B2`), board filters, `/rooms` map, CSV audit export, RBAC (`C1`), CSRF/CSP headers |
| `relevolab/service.py` | Capacity deficit, urgency timing, best-fit backup recommendation (`C2`), atomic `reserve()`/`release()`/`add_note()`/`resolve()` (`C3`) |
| `relevolab/db.py`, `relevolab/schema.sql` | SQLite WAL, foreign keys, `BEGIN IMMEDIATE` transactions & `migrate_v1()` |
| `relevolab/templates/`, `relevolab/static/` | Server-rendered responsive HTML/CSS (`390 px`+), live impact preview & copyable group notices (`B1`) |
| `tests/` | 16 domain/concurrency/migration tests, 7 HTTP contract tests, 5 Playwright E2E tests |
