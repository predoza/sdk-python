from __future__ import annotations

import json
import threading
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Iterator

import pytest

from predoza import HostSignIn
from predoza.doctor import CheckStatus, Doctor, HttpResponse, TransportError, UrllibTransport
from predoza.testing import TestKeys

from .support import NOW, FakeTransport, StaticMembers, frozen


def predoza(keys: TestKeys, drift: int) -> FakeTransport:
    def answer(method: str, url: str, headers: dict[str, str], body: bytes) -> HttpResponse:
        opened = keys.opener().check(json.loads(body)["ticket"], NOW)
        return HttpResponse(
            200,
            {"Date": formatdate(NOW - drift, usegmt=True)},
            json.dumps({"ok": True, "client": "protipster", "site_key": opened.site_key_id}).encode(),
        )

    return FakeTransport(answer)


def doctor(keys: TestKeys, transport: Any) -> Doctor:
    return Doctor(HostSignIn.create(keys.env_value, StaticMembers(), frozen(NOW)), transport)


def test_a_working_setup_passes() -> None:
    keys = TestKeys.create()
    transport = predoza(keys, drift=3)

    report = doctor(keys, transport).run("https://www.example.com")

    assert report.passed, "\n".join(report.lines())
    assert [result.name for result in report.results] == ["Site key", "Page origin", "Predoza check", "Clock"]
    assert "client protipster" in report.lines()[2]
    assert report.results[3].detail == "3 s ahead of Predoza"
    assert transport.sent[0]["url"] == "https://play.predoza.com/v1/host-sign-in/check"
    assert transport.sent[0]["headers"]["Content-Type"] == "application/json"
    assert report.summary() == "4 checks · 4 passed · 0 failed · 0 warnings"


@pytest.mark.parametrize(
    ("drift", "status", "detail"),
    [
        (0, CheckStatus.OK, "in step with Predoza"),
        (15, CheckStatus.WARNING, "15 s ahead of Predoza - fails at 30 s"),
        (-45, CheckStatus.FAILED, "45 s behind Predoza - tickets are refused at 30 s"),
    ],
)
def test_the_clock_is_compared_with_predozas(drift: int, status: CheckStatus, detail: str) -> None:
    keys = TestKeys.create()

    clock = doctor(keys, predoza(keys, drift)).run().result("Clock")

    assert clock is not None
    assert (clock.status, clock.detail) == (status, detail)


@pytest.mark.parametrize("origin", ["http://www.example.com", "https://www.example.com/shop", "www.example.com"])
def test_a_page_origin_that_is_not_https_fails(origin: str) -> None:
    keys = TestKeys.create()

    report = doctor(keys, predoza(keys, 0)).run(origin)

    assert not report.passed
    assert report.results[1].status is CheckStatus.FAILED


def test_predozas_reason_is_shown() -> None:
    transport = FakeTransport(lambda *args: HttpResponse(422, {}, b'{"ok":false,"reason":"unknown_site_key"}'))

    report = Doctor(HostSignIn.create(TestKeys.create().env_value), transport).run()

    assert report.results[1].detail == "refused: unknown_site_key"
    assert not report.passed


def test_an_unexpected_answer_and_an_unreachable_predoza_fail() -> None:
    def unreachable(*args: Any) -> HttpResponse:
        raise TransportError("https://play.predoza.com/v1/host-sign-in/check could not be reached")

    html = Doctor(HostSignIn.create(TestKeys.create().env_value), FakeTransport(lambda *args: HttpResponse(502, {}, b"<html>"))).run()
    down = Doctor(HostSignIn.create(TestKeys.create().env_value), FakeTransport(unreachable)).run()

    assert html.results[1].detail == "unexpected answer 502"
    assert "could not be reached" in down.results[1].detail
    assert not html.passed and not down.passed


def handoff_site(predoza_transport: FakeTransport, guest: HttpResponse, cors: dict[str, str]) -> FakeTransport:
    def answer(method: str, url: str, headers: dict[str, str], body: bytes) -> HttpResponse:
        if url.startswith("https://play.predoza.com"):
            return predoza_transport.send(method, url, headers, body)
        if method == "OPTIONS":
            return HttpResponse(204, cors)
        if "X-Predoza-Handoff" in headers:
            return guest
        return HttpResponse(403)

    return FakeTransport(answer)


def test_the_handoff_route_is_called_as_a_browser_would() -> None:
    keys = TestKeys.create()
    transport = handoff_site(predoza(keys, 0), HttpResponse(204), {})

    report = doctor(keys, transport).run(handoff_url="https://www.example.com:8443/predoza/handoff")

    assert report.passed, "\n".join(report.lines())
    guest = transport.sent[1]
    assert guest["headers"] == {
        "Content-Type": "application/json",
        "Origin": "https://www.example.com:8443",
        "X-Predoza-Handoff": "1",
        "Sec-Fetch-Site": "same-origin",
    }
    assert json.loads(guest["body"]) == {"challenge": "A" * 43, "game": "doctor"}
    assert report.summary() == "6 checks · 6 passed · 0 failed · 0 warnings"


@pytest.mark.parametrize(
    "guest",
    [
        HttpResponse(403, {}, b"<h1>Forbidden (403)</h1><p>CSRF verification failed.</p>"),
        HttpResponse(400, {}, b"The CSRF token is missing."),
        HttpResponse(419),
    ],
)
def test_a_csrf_check_on_the_route_is_named(guest: HttpResponse) -> None:
    keys = TestKeys.create()

    report = doctor(keys, handoff_site(predoza(keys, 0), guest, {"Access-Control-Allow-Origin": "*"})).run(
        handoff_url="https://www.example.com/predoza/handoff"
    )

    route, cors = report.result("Handoff route"), report.result("CORS")
    assert route is not None and cors is not None
    assert "CSRF" in route.detail
    assert report.result("Handoff guard").status is CheckStatus.OK  # type: ignore[union-attr]
    assert cors.status is CheckStatus.FAILED


def test_a_route_behind_a_login_is_named() -> None:
    keys = TestKeys.create()

    report = doctor(keys, handoff_site(predoza(keys, 0), HttpResponse(302, {"Location": "/login"}), {})).run(
        handoff_url="https://www.example.com/predoza/handoff"
    )

    assert report.result("Handoff route").detail == "a guest got 302, expected 204; is the route behind a login or firewall?"  # type: ignore[union-attr]


def test_lines_fall_back_to_ascii() -> None:
    keys = TestKeys.create()

    text = doctor(keys, predoza(keys, 0)).run().render("Predoza", ascii_only=True)

    text.encode("ascii")
    assert " + Site key" in text


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length)
        if self.path == "/redirect":
            self.send_response(302)
            self.send_header("Location", "/elsewhere")
            self.end_headers()
            return
        self.send_response(422 if self.path == "/refuse" else 200)
        self.send_header("X-Seen-Origin", self.headers.get("Origin", ""))
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def local_server() -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.server_close()


def test_the_transport_returns_every_status_and_never_follows_redirects(local_server: str) -> None:
    transport = UrllibTransport(timeout=5)

    ok = transport.send("POST", f"{local_server}/echo", {"Origin": "https://www.example.com"}, b'{"a":1}')
    refused = transport.send("POST", f"{local_server}/refuse", {}, b"{}")
    redirect = transport.send("POST", f"{local_server}/redirect", {}, b"{}")
    preflight = transport.send("OPTIONS", f"{local_server}/echo", {"Origin": "https://doctor.invalid"})

    assert (ok.status, ok.body, ok.header("x-seen-origin")) == (200, b'{"a":1}', "https://www.example.com")
    assert refused.status == 422
    assert (redirect.status, redirect.header("Location")) == (302, "/elsewhere")
    assert preflight.header("Access-Control-Allow-Origin") == "*"


def test_the_transport_reports_an_unreachable_server() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    server.server_close()

    with pytest.raises(TransportError, match="could not be reached"):
        UrllibTransport(timeout=2).send("POST", f"http://127.0.0.1:{port}/", {}, b"{}")
