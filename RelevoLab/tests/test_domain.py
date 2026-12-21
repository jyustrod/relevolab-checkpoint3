from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from relevolab import db, service
from conftest import NOW


REPORTER = {"role": "reporter", "username": "docencia"}
COORDINATOR = {"role": "coordinator", "username": "coordinacion"}
DESCRIPTION = "Fallo de alimentación durante la preparación del laboratorio."


@pytest.mark.parametrize(("available", "in_seconds", "expected"), [
    (24, 0, "watch"), (23, 3601, "at_risk"), (23, 3600, "critical"), (0, -60, "critical"),
])
def test_priority_limits(available, in_seconds, expected):
    assert service.priority(available, 24, NOW + in_seconds, NOW) == expected


def make_case(conn, number=1, category="room", affected=""):
    return service.create(conn, REPORTER, number, category, affected, DESCRIPTION, NOW)


def test_invalid_and_duplicate_reports(app):
    with app.app_context():
        conn = db.connection()
        with pytest.raises(service.RuleError, match="entre 1 y 28"):
            make_case(conn, category="stations", affected="29")
        with pytest.raises(service.RuleError, match="entero"):
            make_case(conn, category="stations", affected="2.5")
        with pytest.raises(service.RuleError, match="12 a 500"):
            service.create(conn, REPORTER, 1, "room", "", " breve ", NOW)
        with pytest.raises(service.RuleError, match="ha terminado"):
            service.create(conn, REPORTER, 1, "room", "", DESCRIPTION, NOW + 100000)
        case_id = make_case(conn, category="stations", affected="4")
        case = service.describe(service.incident(conn, case_id), NOW)
        assert case["priority"] == "watch" and case["available"] == 24
        with pytest.raises(service.RuleError, match="incidencia abierta"):
            make_case(conn)
        assert [x["kind"] for x in service.events(conn, case_id)] == ["reported"]


def test_booking_and_recovery_history(app):
    with app.app_context():
        conn = db.connection()
        case_id = make_case(conn)
        with pytest.raises(service.RuleError, match="coordinación"):
            service.start_review(conn, REPORTER, case_id, NOW)
        with pytest.raises(service.RuleError, match="estado"):
            service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
        service.start_review(conn, COORDINATOR, case_id, NOW)
        candidates = {x["id"]: x for x in service.candidates(conn, service.incident(conn, case_id), NOW)}
        assert candidates["F-101"]["capacity"] == 16
        assert candidates["F-103"]["busy"] and not candidates["F-102"]["busy"]
        for room in ("F-101", "F-103", "invented"):
            with pytest.raises(service.RuleError, match="disponible"):
                service.reserve(conn, COORDINATOR, case_id, room, NOW)
        with pytest.raises(service.RuleError, match="reserva confirmada"):
            service.resolve(conn, COORDINATOR, case_id, "relocated", DESCRIPTION, NOW)
        service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
        with pytest.raises(service.RuleError, match="ya tiene"):
            service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
        service.resolve(conn, COORDINATOR, case_id, "restored", DESCRIPTION, NOW)
        assert service.incident(conn, case_id)["backup_id"] is None
        history = service.events(conn, case_id)
        assert [e["kind"] for e in history] == ["reported", "reviewed", "reserved", "resolved"]
        assert "Se liberó Aula flexible 102" in history[-1]["detail"]
        assert make_case(conn) != case_id


def test_relocated_case_preserves_room_and_disallows_new_report(app):
    with app.app_context():
        conn = db.connection()
        case_id = make_case(conn)
        service.start_review(conn, COORDINATOR, case_id, NOW)
        service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
        service.resolve(conn, COORDINATOR, case_id, "relocated", DESCRIPTION, NOW)
        case = service.incident(conn, case_id)
        assert case["status"] == "resolved" and case["backup_id"] == "F-102"
        with pytest.raises(service.RuleError, match="trasladada"):
            make_case(conn)


def test_overlap_is_serialized_across_connections(app):
    with app.app_context():
        conn = db.connection()
        one, two = make_case(conn, 1), make_case(conn, 2)
        for case_id in (one, two):
            service.start_review(conn, COORDINATOR, case_id, NOW)
    barrier = Barrier(2)

    def try_to_reserve(case_id):
        with app.app_context():
            conn = db.connection()
            barrier.wait(timeout=5)
            try:
                service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
            except service.RuleError:
                return "blocked"
            return "reserved"

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(try_to_reserve, (one, two))) == ["blocked", "reserved"]
    with app.app_context():
        conn = db.connection()
        assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 1
        assert conn.execute("SELECT COUNT(*) FROM events WHERE kind = 'reserved'").fetchone()[0] == 1


def test_contiguous_intervals_can_share_room(app):
    with app.app_context():
        conn = db.connection()
        boundary = conn.execute("SELECT ends FROM sessions WHERE id = 1").fetchone()[0]
        conn.execute("UPDATE sessions SET starts = ?, ends = ? WHERE id = 2", (boundary, boundary + 3600))
        for session_id in (1, 2):
            case_id = make_case(conn, session_id)
            service.start_review(conn, COORDINATOR, case_id, NOW)
            service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
        assert conn.execute("SELECT COUNT(*) FROM reservations").fetchone()[0] == 2


def test_audit_failure_rolls_back_reservation(app, monkeypatch):
    with app.app_context():
        conn = db.connection()
        case_id = make_case(conn)
        service.start_review(conn, COORDINATOR, case_id, NOW)

        def unexpected_failure(*_args):
            raise RuntimeError("Simulated storage error")

        monkeypatch.setattr(service, "_event", unexpected_failure)
        with pytest.raises(RuntimeError, match="Simulated"):
            service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
        assert service.incident(conn, case_id)["backup_id"] is None


def test_no_reservation_when_capacity_is_enough_or_session_over(app):
    with app.app_context():
        conn = db.connection()
        case_id = make_case(conn, category="stations", affected="4")
        service.start_review(conn, COORDINATOR, case_id, NOW)
        with pytest.raises(service.RuleError, match="puestos suficientes"):
            service.reserve(conn, COORDINATOR, case_id, "F-102", NOW)
        another = make_case(conn, 2)
        service.start_review(conn, COORDINATOR, another, NOW)
        with pytest.raises(service.RuleError, match="no está disponible"):
            service.reserve(conn, COORDINATOR, another, "F-102", NOW + 100000)


def test_postponement_requires_shortage_and_no_reservation(app):
    with app.app_context():
        conn = db.connection()
        case_id = make_case(conn)
        service.start_review(conn, COORDINATOR, case_id, NOW)
        service.resolve(conn, COORDINATOR, case_id, "postponed", DESCRIPTION, NOW)
        postponed = service.incident(conn, case_id)
        assert postponed["resolution"] == "postponed" and postponed["backup_id"] is None
        assert [e["kind"] for e in service.events(conn, case_id)] == ["reported", "reviewed", "resolved"]
        with pytest.raises(service.RuleError, match="aplazado"):
            make_case(conn)

        covered = make_case(conn, 2)
        service.start_review(conn, COORDINATOR, covered, NOW)
        service.reserve(conn, COORDINATOR, covered, "F-102", NOW)
        small = make_case(conn, 3, "stations", "4")
        service.start_review(conn, COORDINATOR, small, NOW)
        for another in (covered, small):
            with pytest.raises(service.RuleError, match="déficit y sin reserva"):
                service.resolve(conn, COORDINATOR, another, "postponed", DESCRIPTION, NOW)
            assert service.incident(conn, another)["status"] == "review"


def test_legacy_schema_preserves_original_reservation_and_history(tmp_path):
    import sqlite3
    from pathlib import Path

    from relevolab import create_app

    path = tmp_path / "legacy.sqlite3"
    conn = sqlite3.connect(path, isolation_level=None)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    schema = Path(db.__file__).with_name("schema.sql").read_text(encoding="utf-8")
    conn.executescript(schema.replace("'relocated', 'postponed'", "'relocated'"))
    db.seed(conn, NOW)
    case = make_case(conn)
    service.start_review(conn, COORDINATOR, case, NOW)
    service.reserve(conn, COORDINATOR, case, "F-102", NOW)
    service.resolve(conn, COORDINATOR, case, "relocated", DESCRIPTION, NOW)
    conn.close()
    app = create_app({"DATABASE": str(path), "TESTING": True})
    for _ in range(2):
        with app.app_context():
            conn = db.connection()
            db.prepare(conn)
            assert conn.execute("PRAGMA user_version").fetchone()[0] == 1
            assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
            assert service.incident(conn, case)["backup_id"] == "F-102"
            assert len(service.events(conn, case)) == 4
    with app.app_context():
        conn = db.connection()
        another = make_case(conn, 2)
        service.start_review(conn, COORDINATOR, another, NOW)
        service.resolve(conn, COORDINATOR, another, "postponed", DESCRIPTION, NOW)
        assert service.incident(conn, another)["resolution"] == "postponed"


def test_release_reservation_frees_room_and_logs_audit(app):
    with app.app_context():
        conn = db.connection()
        first = make_case(conn, 1)
        second = make_case(conn, 2)
        service.start_review(conn, COORDINATOR, first, NOW)
        service.start_review(conn, COORDINATOR, second, NOW)
        with pytest.raises(service.RuleError, match="ninguna reserva"):
            service.release(conn, COORDINATOR, first, NOW)
        service.reserve(conn, COORDINATOR, first, "F-102", NOW)
        with pytest.raises(service.RuleError, match="coordinación"):
            service.release(conn, REPORTER, first, NOW)
        with pytest.raises(service.RuleError, match="disponible"):
            service.reserve(conn, COORDINATOR, second, "F-102", NOW)
        service.release(conn, COORDINATOR, first, NOW)
        assert service.incident(conn, first)["backup_id"] is None
        service.reserve(conn, COORDINATOR, second, "F-102", NOW)
        assert service.incident(conn, second)["backup_id"] == "F-102"
        assert any("Reserva liberada: Aula flexible 102" in e["detail"] for e in service.events(conn, first))


def test_coordinator_interim_note_and_audit_csv_sanitization(app):
    with app.app_context():
        conn = db.connection()
        case_id = make_case(conn)
        service.start_review(conn, COORDINATOR, case_id, NOW)
        with pytest.raises(service.RuleError, match="6 a 300"):
            service.add_note(conn, COORDINATOR, case_id, "corto", NOW)
        service.add_note(conn, COORDINATOR, case_id, "=SUM(A1:A2) Técnico en camino al lab.", NOW)
        history = service.events(conn, case_id)
        assert any("Nota de coordinación:" in e["detail"] for e in history)
        case = service.describe(service.incident(conn, case_id), NOW)
        csv_text = service.audit_csv(case, history)
        assert csv_text.startswith("\ufeffIncidencia,")
        assert "RL-001" in csv_text
        assert service._csv_safe("=HYPERLINK(\"http://x\")").startswith("'")


def test_candidates_best_fit_recommendation_and_room_overview(app):
    with app.app_context():
        conn = db.connection()
        first = make_case(conn, 1)
        second = make_case(conn, 2)
        service.start_review(conn, COORDINATOR, first, NOW)
        service.start_review(conn, COORDINATOR, second, NOW)
        cands = {r["id"]: r for r in service.candidates(conn, service.incident(conn, first), NOW)}
        assert cands["F-102"]["recommended"] is True
        assert cands["F-102"]["surplus"] == 4
        assert cands["F-103"]["busy_reason"] == "Bloqueo programado"
        service.reserve(conn, COORDINATOR, first, "F-102", NOW)
        cands2 = {r["id"]: r for r in service.candidates(conn, service.incident(conn, second), NOW)}
        assert cands2["F-102"]["busy"] == 1
        assert cands2["F-102"]["busy_reason"] == f"Reservada por RL-{first:03d}"
        overview = service.room_overview(conn, NOW)
        backups = {r["id"]: r for r in overview["backups"]}
        labs = {r["id"]: r for r in overview["labs"]}
        assert backups["F-102"]["state"] == "reserved"
        assert backups["F-103"]["state"] == "blocked"
        assert backups["F-101"]["state"] == "free"
        assert labs["L-201"]["state"] == "incident"
        assert labs["L-305"]["state"] == "normal"
