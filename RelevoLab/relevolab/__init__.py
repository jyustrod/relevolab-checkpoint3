import os
import secrets
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import (
    Flask, Response, abort, flash, g, redirect, render_template, request, session, url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

from . import db, service


MADRID = ZoneInfo("Europe/Madrid")
PRIORITY = {
    "critical": "Crítica", "at_risk": "En riesgo", "watch": "Seguimiento", "expired": "Sesión finalizada",
}
FILTERS = {
    "all": "Todas",
    "open": "Abiertas",
    "critical": "Críticas",
    "resolved": "Resueltas",
}
DUMMY_HASH = generate_password_hash(secrets.token_hex())


def create_app(config=None):
    app = Flask(__name__, instance_path=str(Path.cwd() / "instance"))
    app.config.from_mapping(
        DATABASE=os.environ.get("RELEVOLAB_DB", str(Path(app.instance_path) / "relevolab.sqlite3")),
        SECRET_KEY=os.environ.get("RELEVOLAB_SECRET") or secrets.token_hex(32),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("RELEVOLAB_HTTPS") == "1",
        PERMANENT_SESSION_LIFETIME=8 * 60 * 60,
        MAX_CONTENT_LENGTH=16_384,
        NOW=time.time,
        DEMO=False,
    )
    if config:
        app.config.update(config)
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    app.teardown_appcontext(db.close)
    with app.app_context():
        db.prepare(db.connection())

    @app.before_request
    def request_context():
        g.now = int(app.config["NOW"]())
        g.user = None
        if request.endpoint in {"static", "health"}:
            return
        if "username" in session:
            g.user = db.connection().execute(
                "SELECT username, name, role FROM users WHERE username = ?", (session["username"],)
            ).fetchone()
        if request.method == "POST":
            supplied = request.form.get("csrf_token", "")
            expected = session.get("csrf_token")
            if not expected or not secrets.compare_digest(expected.encode(), supplied.encode()):
                abort(400, description="La sesión del formulario ha caducado. Recarga la página.")
        if request.endpoint not in {None, "login"} and g.user is None:
            return redirect(url_for("login"))

    @app.after_request
    def response_headers(response):
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'; object-src 'none'"
        )
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.context_processor
    def template_helpers():
        return dict(
            csrf=csrf, status_names=service.STATUS, category_names=service.CATEGORY,
            outcomes=service.OUTCOMES, priority_names=PRIORITY, filter_names=FILTERS,
            demo=app.config["DEMO"],
        )

    @app.template_filter("time_local")
    def time_local(value):
        return datetime.fromtimestamp(value, MADRID).strftime("%H:%M")

    @app.template_filter("day_local")
    def day_local(value):
        return datetime.fromtimestamp(value, MADRID).strftime("%d/%m/%Y")

    @app.get("/healthz")
    def health():
        db.connection().execute("SELECT 1 FROM sessions LIMIT 1").fetchone()
        return {"status": "ok"}

    @app.route("/login", methods=("GET", "POST"))
    def login():
        if g.user:
            return redirect(url_for("board"))
        if request.method == "POST":
            username = request.form.get("username", "").strip().lower()
            password = request.form.get("password", "")
            user = db.connection().execute(
                "SELECT username, password_hash FROM users WHERE username = ?", (username,)
            ).fetchone()
            if check_password_hash(user["password_hash"] if user else DUMMY_HASH, password) and user:
                session.clear()
                session["username"] = user["username"]
                session.permanent = True
                return redirect(url_for("board"))
            flash("Comprueba el usuario y la contraseña.", "error")
        return render_template("login.html")

    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("login"))

    @app.get("/")
    def board():
        conn = db.connection()
        items = service.incidents(conn, g.now)
        active = [x for x in items if x["status"] != "resolved"]
        critical_items = [x for x in active if x["priority"] == "critical" and not x["backup_id"]]
        resolved_items = [x for x in items if x["status"] == "resolved"]

        current_filter = request.args.get("filter", "all")
        if current_filter not in FILTERS:
            current_filter = "all"
        filtered = {
            "all": items,
            "open": active,
            "critical": critical_items,
            "resolved": resolved_items,
        }[current_filter]
        filter_counts = {
            "all": len(items),
            "open": len(active),
            "critical": len(critical_items),
            "resolved": len(resolved_items),
        }

        reportable_ids = {s["id"] for s in service.sessions_for_report(conn, g.now)}
        session_cards = [dict(x) for x in service.upcoming(conn, g.now)]
        for card in session_cards:
            card["case"] = next((x for x in items if x["session_id"] == card["id"]), None)
            card["can_report"] = card["id"] in reportable_ids
        return render_template(
            "board.html", incidents=filtered, total_incidents=len(items),
            current_filter=current_filter, filter_counts=filter_counts,
            recent_sessions=session_cards,
            active=len(active), critical=len(critical_items),
            booked=sum(x["backup_id"] is not None and x["ends"] > g.now for x in items),
            today=g.now,
        )

    @app.get("/rooms")
    def rooms():
        overview = service.room_overview(db.connection(), g.now)
        return render_template(
            "rooms.html", backups=overview["backups"], labs=overview["labs"], today=g.now,
        )

    @app.route("/incidents/new", methods=("GET", "POST"))
    def new():
        conn = db.connection()
        if request.method == "POST":
            try:
                case_id = service.create(
                    conn, g.user, request.form.get("session_id", type=int),
                    request.form.get("category", ""), request.form.get("affected", ""),
                    request.form.get("description", ""), g.now,
                )
            except service.RuleError as error:
                flash(str(error), "error")
                return render_template(
                    "new.html", sessions=service.sessions_for_report(conn, g.now),
                    selected_session=request.form.get("session_id", ""),
                ), 422
            flash("Incidencia comunicada a coordinación.", "success")
            return redirect(url_for("detail", incident_id=case_id), code=303)
        return render_template(
            "new.html", sessions=service.sessions_for_report(conn, g.now),
            selected_session=request.args.get("session_id", ""),
        )

    @app.get("/incidents/<int:incident_id>")
    def detail(incident_id):
        conn = db.connection()
        case = service.incident(conn, incident_id)
        if case is None:
            abort(404)
        case = service.describe(case, g.now)
        rooms_list = (
            service.candidates(conn, case, g.now)
            if case["shortage"] and g.user["role"] == "coordinator" else []
        )
        return render_template(
            "detail.html", case=case, rooms=rooms_list, history=service.events(conn, incident_id),
            eligible=any(not room["busy"] and room["capacity"] >= case["attendees"] for room in rooms_list),
            can_postpone=service.can_postpone(case, g.now),
        )

    @app.get("/incidents/<int:incident_id>/audit.csv")
    def export_audit(incident_id):
        conn = db.connection()
        case = service.incident(conn, incident_id)
        if case is None:
            abort(404)
        payload = service.audit_csv(case, service.events(conn, incident_id))
        filename = f"RL-{case['id']:03d}-auditoria.csv"
        return Response(
            payload,
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/incidents/<int:incident_id>/<action>")
    def advance(incident_id, action):
        if g.user["role"] != "coordinator":
            abort(403)
        conn = db.connection()
        if service.incident(conn, incident_id) is None:
            abort(404)
        try:
            if action == "review":
                service.start_review(conn, g.user, incident_id, g.now)
                message = "Revisión iniciada."
            elif action == "reserve":
                service.reserve(conn, g.user, incident_id, request.form.get("room_id", ""), g.now)
                message = "Aula alternativa reservada."
            elif action == "release":
                service.release(conn, g.user, incident_id, g.now)
                message = "Reserva liberada. Puedes seleccionar otra alternativa."
            elif action == "note":
                service.add_note(conn, g.user, incident_id, request.form.get("update_note", ""), g.now)
                message = "Nota de seguimiento añadida al historial."
            elif action == "resolve":
                service.resolve(conn, g.user, incident_id, request.form.get("outcome", ""),
                                request.form.get("note", ""), g.now)
                message = "Incidencia resuelta."
            else:
                abort(404)
        except service.RuleError as error:
            flash(str(error), "error")
        else:
            flash(message, "success")
        return redirect(url_for("detail", incident_id=incident_id), code=303)

    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    @app.errorhandler(413)
    def error_page(error):
        messages = {
            400: error.description, 403: "Tu cuenta no tiene permiso para esta acción.",
            404: "La página o incidencia solicitada no existe.",
            413: "El formulario supera el tamaño permitido.",
        }
        return render_template("error.html", code=error.code, message=messages[error.code]), error.code

    return app


def csrf():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]
