import json
import math
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from playwright.sync_api import expect, sync_playwright

from conftest import ROOT


@pytest.fixture
def live(tmp_path_factory):
    scratch = tmp_path_factory.mktemp("relevolab-live")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    base_url = f"http://127.0.0.1:{port}"
    env = {**os.environ, "RELEVOLAB_DB": str(scratch / "demo.sqlite3"), "RELEVOLAB_HTTPS": "0"}
    with (scratch / "server.log").open("w+", encoding="utf-8") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "relevolab", "--demo", "--port", str(port)],
            cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
        )
        try:
            for _ in range(100):
                if process.poll() is not None:
                    break
                try:
                    with urllib.request.urlopen(f"{base_url}/healthz", timeout=.2) as response:
                        if response.status == 200:
                            break
                except (OSError, urllib.error.URLError):
                    time.sleep(.1)
            else:
                pytest.fail("The demo server did not become ready.")
            if process.poll() is not None:
                log.seek(0)
                pytest.fail(log.read())
            yield base_url
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as pw:
        instance = pw.chromium.launch(channel=os.environ.get("RELEVOLAB_BROWSER") or None)
        yield instance
        instance.close()


@pytest.fixture(scope="module")
def evidence():
    target = os.environ.get("RELEVOLAB_EVIDENCE")
    if target:
        path = Path(target)
        path.mkdir(parents=True, exist_ok=True)
        return path
    return None


def sign_in(page, username):
    page.get_by_label("Usuario", exact=True).fill(username)
    page.get_by_label("Contraseña", exact=True).fill("AulaDemo2026!")
    page.get_by_role("button", name="Entrar al panel").click()
    expect(page.get_by_role("heading", name="Panel de continuidad")).to_be_visible()


def screenshot(page, evidence, name):
    if evidence:
        page.screenshot(path=evidence / (name + ".png"), full_page=True)


def test_acceptance_report_triage_relocation(live, browser, evidence):
    page = browser.new_page(viewport={"width": 1366, "height": 900}, locale="es-ES")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(live)
        screenshot(page, evidence, "01-acceso")
        sign_in(page, "docencia")
        page.get_by_role("link", name="Comunicar incidencia").click()
        page.get_by_label("Práctica afectada").select_option("1")
        page.get_by_label("Tipo de incidencia").select_option("room")
        expect(page.get_by_label("Puestos fuera de servicio")).to_be_hidden()
        page.get_by_label("Describe la avería").fill("El cuadro eléctrico del laboratorio se ha desconectado.")
        page.get_by_role("button", name="Enviar incidencia").click()
        expect(page.get_by_text("Incidencia comunicada a coordinación.")).to_be_visible()
        expect(page.get_by_role("button", name="Iniciar revisión")).to_have_count(0)
        detail_url = page.url
        page.get_by_role("button", name="Salir").click()
        sign_in(page, "coordinacion")
        expect(page.get_by_text("Críticas sin alternativa")).to_be_visible()
        screenshot(page, evidence, "02-panel")
        page.get_by_role("link", name="RL-001", exact=False).click()
        page.get_by_role("button", name="Iniciar revisión").click()
        expect(page.get_by_text("Capacidad insuficiente")).to_be_visible()
        expect(page.get_by_text("Ocupada en esa franja")).to_be_visible()
        screenshot(page, evidence, "03-alternativas")
        page.get_by_role("button", name="Reservar Aula flexible 102").click()
        expect(page.get_by_text("Aula alternativa reservada.")).to_be_visible()
        page.get_by_label("Resultado del cierre").select_option("relocated")
        page.get_by_label("Nota de cierre").fill("Docencia ha sido informada del traslado para esta sesión.")
        page.get_by_role("button", name="Resolver incidencia").click()
        expect(page.get_by_text("Incidencia resuelta.")).to_be_visible()
        expect(page.locator(".timeline li")).to_have_count(4)
        screenshot(page, evidence, "04-historial")
        page.get_by_role("button", name="Salir").click()
        sign_in(page, "docencia")
        expect(page.get_by_text("Trasladada", exact=True)).to_be_visible()
        page.goto(detail_url)
        expect(page.get_by_text("Sesión trasladada", exact=True)).to_be_visible()
        assert not errors
    finally:
        page.close()


def test_mobile_keyboard_and_report_validation(live, browser, evidence):
    page = browser.new_page(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
    try:
        page.goto(live)
        page.keyboard.press("Tab")
        expect(page.get_by_role("link", name="Ir al contenido")).to_be_focused()
        sign_in(page, "docencia")
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        screenshot(page, evidence, "05-movil")
        page.get_by_role("link", name="Comunicar incidencia").click()
        page.get_by_label("Práctica afectada").select_option("3")
        page.get_by_label("Tipo de incidencia").select_option("stations")
        expect(page.get_by_label("Puestos fuera de servicio")).to_be_visible()
        page.get_by_label("Puestos fuera de servicio").fill("25")
        page.get_by_label("Describe la avería").fill("Varios equipos no arrancan tras el mantenimiento.")
        page.get_by_role("button", name="Enviar incidencia").click()
        expect(page.get_by_role("alert")).to_have_text("Indica entre 1 y 24 puestos afectados.")
        expect(page.get_by_label("Describe la avería")).to_have_value(
            "Varios equipos no arrancan tras el mantenimiento."
        )
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        screenshot(page, evidence, "11-validacion-movil")
    finally:
        page.close()


def test_board_response_budget(live, browser, evidence):
    page = browser.new_page()
    try:
        page.goto(live)
        sign_in(page, "coordinacion")
        target = page.url
        csrf = page.locator('input[name="csrf_token"]').first.get_attribute("value")
        for session, category, affected in (("1", "room", ""), ("2", "room", ""), ("3", "stations", "4")):
            response = page.request.post(f"{live}/incidents/new", form={
                "csrf_token": csrf, "session_id": session, "category": category,
                "affected": affected, "description": "Avería de referencia para medir el panel.",
            }, max_redirects=0)
            assert response.status == 303
        elapsed = []
        for _ in range(30):
            start = time.perf_counter()
            response = page.request.get(target)
            assert response.ok and "Panel de continuidad" in response.text()
            elapsed.append(round((time.perf_counter() - start) * 1000, 3))
        p95 = sorted(elapsed)[math.ceil(.95 * len(elapsed)) - 1]
        if evidence:
            (evidence / "06-latencia.json").write_text(json.dumps({
                "metric": "Authenticated local HTTP GET /, response body read",
                "method": "30 sequential requests, nearest-rank p95",
                "dataset": "4 sessions and 3 open incidents",
                "samples_ms": elapsed, "p95_ms": p95, "limit_ms": 500,
                "python": sys.version.split()[0], "browser": browser.version,
                "platform": sys.platform,
            }, indent=2) + "\n", encoding="utf-8")
        assert p95 < 500
    finally:
        page.close()


def test_acceptance_postpone_when_no_eligible_room(live, browser, evidence):
    page = browser.new_page(viewport={"width": 1366, "height": 900}, locale="es-ES")

    def open_case(session):
        page.goto(live)
        page.get_by_role("link", name="Comunicar incidencia").click()
        page.get_by_label("Práctica afectada").select_option(session)
        page.get_by_label("Tipo de incidencia").select_option("room")
        page.get_by_label("Describe la avería").fill("Caída de alimentación que impide usar el laboratorio.")
        page.get_by_role("button", name="Enviar incidencia").click()
        page.get_by_role("button", name="Iniciar revisión").click()

    try:
        page.goto(live)
        sign_in(page, "coordinacion")
        open_case("1")
        page.get_by_role("button", name="Reservar Aula flexible 102").click()
        expect(page.get_by_text("Aula alternativa reservada.")).to_be_visible()
        open_case("2")
        expect(page.get_by_text("No hay alternativas reservables", exact=False)).to_be_visible()
        expect(page.get_by_role("button", name="Reservar Aula flexible 102")).to_have_count(0)
        expect(page.get_by_text("Ocupada en esa franja", exact=True)).to_have_count(2)
        screenshot(page, evidence, "09-sin-alternativas")
        page.get_by_label("Resultado del cierre").select_option("postponed")
        page.get_by_label("Nota de cierre").fill("Se avisará al grupo del nuevo horario por el canal docente.")
        page.get_by_role("button", name="Resolver incidencia").click()
        expect(page.get_by_text("Sesión aplazada", exact=True)).to_be_visible()
        expect(page.locator(".timeline li")).to_have_count(3)
        page.get_by_role("link", name="Volver al panel").click()
        expect(page.get_by_role("link", name="Aplazada")).to_be_visible()
        expect(page.locator(".metric").filter(has_text="Reservas vigentes")).to_contain_text("1")
        screenshot(page, evidence, "10-aplazamiento")
    finally:
        page.close()


def test_acceptance_live_preview_release_filters_and_rooms_map(live, browser):
    page = browser.new_page(viewport={"width": 1366, "height": 900}, locale="es-ES")
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.goto(live)
        sign_in(page, "coordinacion")
        page.get_by_role("link", name="Reportar incidencia para Práctica de Redes").click()
        expect(page.get_by_label("Práctica afectada")).to_have_value("1")
        page.get_by_label("Tipo de incidencia").select_option("stations")
        page.get_by_label("Puestos fuera de servicio").fill("10")
        expect(page.locator("#impact-preview")).to_contain_text("déficit de 6 plazas")
        page.get_by_label("Describe la avería").fill("Diez equipos de la fila delantera no reciben señal de red.")
        page.get_by_role("button", name="Enviar incidencia").click()
        page.get_by_role("button", name="Iniciar revisión").click()
        expect(page.get_by_text("Ajuste óptimo (+4)")).to_be_visible()
        page.get_by_role("button", name="Reservar Aula flexible 102").click()
        expect(page.get_by_text("Aviso listo para el grupo")).to_be_visible()
        page.get_by_role("button", name="Liberar reserva").click()
        expect(page.get_by_text("Reserva liberada. Puedes seleccionar otra alternativa.")).to_be_visible()
        page.get_by_role("link", name="Mapa de aulas").click()
        expect(page.get_by_role("heading", name="Mapa de aulas")).to_be_visible()
        expect(page.locator(".pill", has_text="Bloqueo programado")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.get_by_role("link", name="Panel de continuidad").click()
        page.get_by_role("link", name="Críticas", exact=False).click()
        expect(page.get_by_role("link", name="RL-001", exact=False)).to_be_visible()
        assert not errors
    finally:
        page.close()
