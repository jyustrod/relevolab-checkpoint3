from .db import transaction


DETAIL = """
    SELECT i.*, s.title, s.starts, s.ends, s.attendees, p.id AS planned_id,
           p.name AS planned_room, p.capacity, r.room_id AS backup_id,
           b.name AS backup_room, u.name AS reporter_name
    FROM incidents i
    JOIN sessions s ON s.id = i.session_id
    JOIN rooms p ON p.id = s.room_id
    JOIN users u ON u.username = i.reporter
    LEFT JOIN reservations r ON r.incident_id = i.id
    LEFT JOIN rooms b ON b.id = r.room_id
"""

STATUS = {"new": "Nueva", "review": "En revisión", "resolved": "Resuelta"}
CATEGORY = {"room": "Aula inoperativa", "stations": "Puestos fuera de servicio"}
OUTCOMES = {
    "restored": "Aula original recuperada",
    "relocated": "Sesión trasladada",
    "postponed": "Sesión aplazada",
}


class RuleError(ValueError):
    """A rejected operation with a message suitable for the user."""


def priority(available, attendees, starts, now):
    if available >= attendees:
        return "watch"
    return "critical" if starts - now <= 60 * 60 else "at_risk"


def describe(row, now):
    case = dict(row)
    case["available"] = 0 if row["category"] == "room" else row["capacity"] - row["affected"]
    case["priority"] = (
        "expired" if row["ends"] <= now
        else priority(case["available"], row["attendees"], row["starts"], now)
    )
    case["shortage"] = max(0, row["attendees"] - case["available"])
    return case


def incident(db, incident_id):
    return db.execute(DETAIL + " WHERE i.id = ?", (incident_id,)).fetchone()


def upcoming(db, now):
    return db.execute("""
        SELECT s.*, r.name AS room, r.capacity
        FROM sessions s JOIN rooms r ON r.id = s.room_id
        WHERE s.ends > ? ORDER BY s.starts
    """, (now,)).fetchall()


def sessions_for_report(db, now):
    return db.execute("""
        SELECT s.*, r.name AS room, r.capacity
        FROM sessions s JOIN rooms r ON r.id = s.room_id
        WHERE s.ends > ? AND NOT EXISTS (
            SELECT 1 FROM incidents i WHERE i.session_id = s.id
            AND (i.status != 'resolved' OR i.resolution IN ('relocated', 'postponed'))
        ) ORDER BY s.starts
    """, (now,)).fetchall()


def incidents(db, now):
    items = [describe(row, now) for row in db.execute(DETAIL + " ORDER BY i.id DESC")]
    rank = {"critical": 0, "at_risk": 1, "watch": 2, "expired": 3}
    return sorted(items, key=lambda x: (
        x["status"] == "resolved", x["priority"] == "expired", bool(x["backup_id"]),
        rank[x["priority"]], x["starts"], -x["id"],
    ))


def events(db, incident_id):
    return db.execute("""
        SELECT e.*, u.name FROM events e JOIN users u ON u.username = e.actor
        WHERE incident_id = ? ORDER BY e.id
    """, (incident_id,)).fetchall()


def _event(db, case_id, actor, kind, message, now):
    db.execute("""
        INSERT INTO events (incident_id, actor, kind, detail, happened) VALUES (?, ?, ?, ?, ?)
    """, (case_id, actor, kind, message, now))


def _coordinator(actor):
    if actor["role"] != "coordinator":
        raise RuleError("Esta acción corresponde a coordinación.")


def _in_state(case, expected):
    if case is None:
        raise RuleError("La incidencia ya no está disponible.")
    if case["status"] != expected:
        raise RuleError("El estado cambió. Actualiza la página y comprueba la última acción.")


def create(db, actor, session_id, category, affected_text, description, now):
    description = description.strip()
    if category not in CATEGORY or not 12 <= len(description) <= 500:
        raise RuleError("Selecciona el tipo y escribe una descripción de 12 a 500 caracteres.")
    try:
        affected = int(affected_text) if category == "stations" else 0
    except ValueError:
        raise RuleError("Indica un número entero de puestos afectados.") from None
    with transaction(db):
        session_row = next((x for x in sessions_for_report(db, now) if x["id"] == session_id), None)
        if session_row is None:
            raise RuleError("La sesión ha terminado, ya tiene una incidencia abierta, ha sido trasladada o se ha aplazado.")
        if category == "stations" and not 1 <= affected <= session_row["capacity"]:
            raise RuleError(f"Indica entre 1 y {session_row['capacity']} puestos afectados.")
        result = db.execute("""
            INSERT INTO incidents (session_id, reporter, category, affected, description, created)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (session_id, actor["username"], category, affected, description, now))
        case_id = result.lastrowid
        _event(db, case_id, actor["username"], "reported", "Incidencia comunicada.", now)
        return case_id


def start_review(db, actor, case_id, now):
    _coordinator(actor)
    with transaction(db):
        _in_state(incident(db, case_id), "new")
        db.execute("UPDATE incidents SET status = 'review' WHERE id = ?", (case_id,))
        _event(db, case_id, actor["username"], "reviewed", "Coordinación inició la revisión.", now)


def candidates(db, case, now):
    if case["status"] != "review" or case["backup_id"] or case["ends"] <= now:
        return []
    return db.execute("""
        SELECT r.id, r.name, r.capacity,
               EXISTS (SELECT 1 FROM room_blocks b
                       WHERE b.room_id = r.id AND b.starts < ? AND b.ends > ?)
               OR EXISTS (SELECT 1 FROM reservations x
                          WHERE x.room_id = r.id AND x.starts < ? AND x.ends > ?)
               OR EXISTS (SELECT 1 FROM sessions s
                          WHERE s.room_id = r.id AND s.starts < ? AND s.ends > ?) AS busy
        FROM rooms r WHERE r.backup = 1 AND r.id != ?
        ORDER BY r.capacity, r.id
    """, (case["ends"], case["starts"], case["ends"], case["starts"],
          case["ends"], case["starts"], case["planned_id"])).fetchall()


def reserve(db, actor, case_id, room_id, now):
    _coordinator(actor)
    with transaction(db):
        case = incident(db, case_id)
        _in_state(case, "review")
        if case["backup_id"]:
            raise RuleError("Esta incidencia ya tiene un aula reservada.")
        if describe(case, now)["shortage"] == 0:
            raise RuleError("La sesión dispone de puestos suficientes para el grupo.")
        room = next((r for r in candidates(db, case, now) if r["id"] == room_id), None)
        if room is None or room["busy"] or room["capacity"] < case["attendees"]:
            raise RuleError("El aula ya no está disponible o no tiene plazas suficientes.")
        db.execute("INSERT INTO reservations VALUES (?, ?, ?, ?)",
                   (case_id, room_id, case["starts"], case["ends"]))
        _event(db, case_id, actor["username"], "reserved", f"Alternativa reservada: {room['name']}.", now)


def can_postpone(case, now):
    return not case["backup_id"] and describe(case, now)["shortage"] > 0


def resolve(db, actor, case_id, outcome, note, now):
    _coordinator(actor)
    note = note.strip()
    if outcome not in OUTCOMES or not 12 <= len(note) <= 300:
        raise RuleError("Indica el resultado y una nota de cierre de 12 a 300 caracteres.")
    with transaction(db):
        case = incident(db, case_id)
        _in_state(case, "review")
        if outcome == "relocated" and not case["backup_id"]:
            raise RuleError("Para cerrar como traslado necesitas una reserva confirmada.")
        if outcome == "postponed" and not can_postpone(case, now):
            raise RuleError("Solo se puede aplazar una sesión con déficit y sin reserva confirmada.")
        if outcome == "restored" and case["backup_id"]:
            db.execute("DELETE FROM reservations WHERE incident_id = ?", (case_id,))
            note += f" Se liberó {case['backup_room']}."
        db.execute("UPDATE incidents SET status = 'resolved', resolution = ? WHERE id = ?",
                   (outcome, case_id))
        _event(db, case_id, actor["username"], "resolved", f"{OUTCOMES[outcome]}. {note}", now)
