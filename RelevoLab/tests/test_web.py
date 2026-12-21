from conftest import log_in, submit, token


def make_report(client, description="La alimentación del aula se ha interrumpido."):
    return submit(client, "/incidents/new", {
        "session_id": "1", "category": "room", "description": description,
    })


def test_health_and_login_contract(app):
    client = app.test_client()
    assert client.get("/").location.endswith("/login")
    assert client.get("/healthz").json == {"status": "ok"}
    response = client.get("/login")
    assert response.headers["Cache-Control"] == "no-store"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    failure = client.post("/login", data={
        "username": "docencia", "password": "incorrect", "csrf_token": token(response.data),
    })
    assert "Comprueba el usuario" in failure.text
    valid = log_in(client, "docencia")
    assert valid.status_code == 302
    assert "HttpOnly" in valid.headers["Set-Cookie"] and "SameSite=Lax" in valid.headers["Set-Cookie"]


def test_invalid_csrf_and_reporter_permissions(app):
    client = app.test_client()
    log_in(client, "docencia")
    assert client.post("/incidents/new").status_code == 400
    assert client.post("/incidents/new", data={"csrf_token": "é"}).status_code == 400
    created = make_report(client)
    assert created.status_code == 303
    assert submit(client, created.location + "/review").status_code == 403
    assert submit(client, created.location + "/reserve", {"room_id": "F-102"}).status_code == 403
    assert submit(client, created.location + "/resolve").status_code == 403
    assert "Iniciar revisión" not in client.get(created.location).text
    assert submit(client, "/logout").status_code == 302
    assert client.get(created.location).location.endswith("/login")


def test_form_rejects_bad_input_and_escapes_text(app):
    client = app.test_client()
    log_in(client, "docencia")
    too_short = make_report(client, "Avería")
    assert too_short.status_code == 422 and "12 a 500 caracteres" in too_short.text
    result = make_report(client, "Descripción de ejemplo <b>con marcado</b>.")
    detail = client.get(result.location)
    assert "&lt;b&gt;con marcado&lt;/b&gt;" in detail.text
    assert client.get("/incidents/999").status_code == 404


def test_http_flow_and_persistence_across_app_restart(app):
    from relevolab import create_app

    reporter = app.test_client()
    log_in(reporter, "docencia")
    address = make_report(reporter).location
    with app.test_client() as client:
        log_in(client, "coordinacion")
        assert submit(client, address + "/review").status_code == 303
        assert submit(client, address + "/reserve", {"room_id": "F-102"}).status_code == 303
        assert submit(client, address + "/resolve", {
            "outcome": "relocated", "note": "La coordinación confirma el cambio de aula.",
        }).status_code == 303
    reopened = create_app(dict(app.config)).test_client()
    log_in(reopened, "docencia")
    assert "Sesión trasladada" in reopened.get(address).text
    assert "Aula flexible 102" in reopened.get("/").text


def test_request_size_limit(app):
    client = app.test_client()
    log_in(client, "docencia")
    assert make_report(client, "x" * 17_000).status_code == 413


def test_dashboard_counts_valid_reserved_and_unresolved_expired_cases(app):
    import re

    from conftest import NOW

    def metric(client, label):
        return int(re.search(rf"<strong>(\d+)</strong><span>{label}</span>", client.get("/").text)[1])

    client = app.test_client()
    log_in(client, "coordinacion")
    address = make_report(client).location
    assert metric(client, "Críticas sin alternativa") == 1
    submit(client, address + "/review")
    submit(client, address + "/reserve", {"room_id": "F-102"})
    submit(client, address + "/resolve", {
        "outcome": "relocated", "note": "La coordinación confirma el cambio de aula.",
    })
    assert metric(client, "Reservas vigentes") == 1
    another = submit(client, "/incidents/new", {
        "session_id": "2", "category": "room", "description": "Se interrumpió la alimentación del aula.",
    })
    assert another.status_code == 303
    app.config["NOW"] = lambda: NOW + 10_000
    assert metric(client, "Reservas vigentes") == 0
    assert metric(client, "Críticas sin alternativa") == 0
    assert "Sesión finalizada" in client.get(another.location).text
