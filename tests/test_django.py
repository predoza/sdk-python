from __future__ import annotations

import io
import json
import time
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, override_settings

from predoza.doctor import HttpResponse, UrllibTransport
from predoza.testing import FakeFrame, TestKeys

from .support import ORIGIN


@pytest.fixture
def keys() -> Any:
    keys = TestKeys.create()
    with override_settings(PREDOZA={"MEMBERS": "tests.support.StaticMembers", "SITE_KEY": keys.env_value, "REGISTER_URL": "/join"}):
        yield keys


def handoff(client: Client, frame: FakeFrame, origin: str = ORIGIN, method: str = "post") -> Any:
    return client.generic(
        method.upper(),
        "/predoza/handoff",
        data=frame.body(),
        content_type="application/json",
        headers={k: v for k, v in frame.headers(origin).items() if k != "Content-Type"},
        secure=True,
        HTTP_HOST="www.example.com",
    )


def test_a_logged_in_member_gets_a_ticket_and_a_guest_gets_nothing(keys: TestKeys) -> None:
    frame = FakeFrame()
    member = Client(enforce_csrf_checks=True)
    member.cookies["member"] = "48213"

    response = handoff(member, frame)

    assert response.status_code == 200
    assert response["Cache-Control"] == "no-store"
    claims = keys.opener().open(json.loads(response.content)["ticket"], frame.game, frame.verifier, int(time.time())).claims
    assert (claims["sub"], claims["nickname"]) == ("48213", "catenaccio")
    guest = handoff(Client(enforce_csrf_checks=True), frame)
    assert guest.status_code == 204
    assert "Content-Type" not in guest
    assert "Set-Cookie" not in guest


def test_another_site_and_other_methods_are_refused(keys: TestKeys) -> None:
    client = Client()
    client.cookies["member"] = "48213"

    assert handoff(client, FakeFrame(), "https://evil.example.net").status_code == 403
    response = handoff(client, FakeFrame(), method="get")
    assert (response.status_code, response["Allow"], response["Cache-Control"]) == (405, "POST", "no-store")


@pytest.mark.parametrize("cookie", ["hijacked", "impersonator"])
def test_impersonated_sessions_play_as_guests(keys: TestKeys, cookie: str) -> None:
    client = Client()
    client.cookies["member"] = "48213"
    client.cookies[cookie] = "1"

    assert handoff(client, FakeFrame()).status_code == 204


def test_refusal_rules_make_the_user_a_guest(keys: TestKeys) -> None:
    client = Client()
    client.cookies["member"] = "48213"

    with override_settings(PREDOZA={"MEMBERS": "tests.support.StaticMembers", "SITE_KEY": keys.env_value, "REFUSE_WHEN": [lambda request: True]}):
        assert handoff(client, FakeFrame()).status_code == 204


def test_a_missing_members_setting_is_explained() -> None:
    from django.core.exceptions import ImproperlyConfigured

    from predoza.django.conf import host_sign_in

    with override_settings(PREDOZA={"SITE_KEY": TestKeys.create().env_value}):
        with pytest.raises(ImproperlyConfigured, match="MEMBERS"):
            host_sign_in()


def test_the_tag_prints_the_script_once_per_page(keys: TestKeys) -> None:
    html = Client().get("/game").content.decode()

    assert html.count("<script") == 1
    assert '<div data-predoza-game="sf_CDSofyqv" data-lang="pt_BR"></div>' in html
    assert 'data-auth-url="/predoza/handoff" data-login-url="/accounts/login/" data-register-url="/join"' in html
    assert '<div class="my-6" data-predoza-game="sf_another1" data-lang="pl" data-title="{{ 7 }}"></div>' in html


def test_the_hub_tag_shares_the_page_script_with_games(keys: TestKeys) -> None:
    html = Client().get("/hub").content.decode()

    assert html.count("<script") == 1
    assert html.startswith('<div class="my-6" data-predoza-hub="hb_K3v9QwLm" data-lang="pt_BR"></div>\n<script async')
    assert '<div data-predoza-game="sf_CDSofyqv" data-lang="pt_BR"></div>' in html


def test_the_doctor_command_checks_the_key_with_predoza(keys: TestKeys, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str] = []

    def send(self: Any, method: str, url: str, headers: Any = None, body: bytes = b"") -> HttpResponse:
        sent.append(url)
        site_key = keys.opener().check(json.loads(body)["ticket"], int(time.time())).site_key_id
        return HttpResponse(200, {}, json.dumps({"ok": True, "client": "example", "site_key": site_key}).encode())

    monkeypatch.setattr(UrllibTransport, "send", send)
    out = io.StringIO()

    call_command("predoza_doctor", "--origin", ORIGIN, stdout=out)

    assert sent == ["https://play.predoza.com/v1/host-sign-in/check"]
    assert "ticket opened · client example" in out.getvalue()
    assert "3 checks · 3 passed · 0 failed · 0 warnings" in out.getvalue()


def test_the_doctor_command_fails_on_a_refusal(keys: TestKeys, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(UrllibTransport, "send", lambda *args, **kwargs: HttpResponse(422, {}, b'{"ok":false,"reason":"unknown_site_key"}'))

    with pytest.raises(CommandError):
        call_command("predoza_doctor", stdout=io.StringIO())


def test_the_doctor_command_explains_a_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PREDOZA_SITE_KEY", raising=False)

    with override_settings(PREDOZA={}), pytest.raises(CommandError, match="PREDOZA_SITE_KEY"):
        call_command("predoza_doctor", stdout=io.StringIO())
