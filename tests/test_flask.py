from __future__ import annotations

import json
import time
from typing import Any, Optional

import pytest
from flask import Flask, render_template_string
from flask_login import LoginManager, UserMixin, login_user
from flask_wtf.csrf import CSRFProtect

from predoza.flask import Predoza
from predoza.testing import FakeFrame, TestKeys

from .support import ORIGIN, SiteUser, StaticMembers


class LoggedIn(UserMixin):
    def __init__(self, user_id: str) -> None:
        self.id = user_id


def members(user: Any) -> Any:
    return StaticMembers().member_for(SiteUser(user.id))


def make_app(keys: TestKeys, csrf_first: bool = True, **options: Any) -> Flask:
    app = Flask(__name__)
    app.config.update(SECRET_KEY="test", PREDOZA_SITE_KEY=keys.env_value)
    if csrf_first:
        CSRFProtect(app)
    predoza = Predoza(app, members=members, **options)
    if not csrf_first:
        CSRFProtect(app)

    @app.get("/login")
    def login() -> str:
        return ""

    @app.get("/game")
    def game() -> str:
        return render_template_string(
            '{{ predoza_game("sf_CDSofyqv") }} {{ predoza_game("sf_another1", lang="pl", title=title, class="my-6") }}',
            title="{{ 7 }}",
        )

    @app.get("/hub")
    def hub() -> str:
        return render_template_string('{{ predoza_hub("hb_K3v9QwLm", class="my-6") }} {{ predoza_game("sf_CDSofyqv") }}')

    app.extensions["predoza_test"] = predoza
    return app


def with_flask_login(app: Flask, user: Optional[SiteUser]) -> None:
    manager = LoginManager(app)
    manager.user_loader(lambda user_id: LoggedIn(user_id))

    @app.before_request
    def sign_in() -> None:
        if user is not None:
            login_user(LoggedIn(user.id))


def post(app: Flask, frame: FakeFrame, origin: str = ORIGIN, method: str = "POST") -> Any:
    return app.test_client().open(
        "/predoza/handoff",
        method=method,
        base_url="https://www.example.com",
        data=frame.body(),
        headers=frame.headers(origin),
    )


@pytest.mark.parametrize("csrf_first", [True, False])
def test_a_logged_in_member_gets_a_ticket_past_the_csrf_check(csrf_first: bool) -> None:
    keys = TestKeys.create()
    frame = FakeFrame()
    app = make_app(keys, csrf_first)
    with_flask_login(app, SiteUser("48213"))

    response = post(app, frame)

    assert response.status_code == 200
    assert response.headers["Cache-Control"] == "no-store"
    claims = keys.opener().open(response.get_json()["ticket"], frame.game, frame.verifier, int(time.time())).claims
    assert claims["sub"] == "48213"


def test_a_guest_gets_nothing() -> None:
    keys = TestKeys.create()
    app = make_app(keys)
    with_flask_login(app, None)

    response = post(app, FakeFrame())

    assert (response.status_code, response.data) == (204, b"")
    assert "Content-Type" not in response.headers
    assert "Set-Cookie" not in response.headers


def test_a_custom_current_user_and_refusal_rules() -> None:
    keys = TestKeys.create()
    member = make_app(keys, current_user=lambda: SiteUser("7"))
    refused = make_app(keys, current_user=lambda: SiteUser("7"), refuse_when=[lambda request: request.cookies.get("as") is None])

    assert post(member, FakeFrame()).status_code == 200
    assert post(refused, FakeFrame()).status_code == 204


def test_another_site_and_other_methods_are_refused() -> None:
    app = make_app(TestKeys.create(), current_user=lambda: SiteUser("7"))

    assert post(app, FakeFrame(), "https://evil.example.net").status_code == 403
    for method in ("GET", "OPTIONS"):
        response = post(app, FakeFrame(), method=method)
        assert (response.status_code, response.headers["Allow"], response.headers["Cache-Control"]) == (405, "POST", "no-store")
        assert "Access-Control-Allow-Origin" not in response.headers


def test_the_template_function_prints_the_script_once_per_page() -> None:
    app = make_app(TestKeys.create(), current_user=lambda: None, login_url="login", register_url="https://www.example.com/join")

    html = app.test_client().get("/game").get_data(as_text=True)

    assert html.count("<script") == 1
    assert 'data-auth-url="/predoza/handoff" data-login-url="/login" data-register-url="https://www.example.com/join"' in html
    assert '<div class="my-6" data-predoza-game="sf_another1" data-lang="pl" data-title="{{ 7 }}"></div>' in html


def test_a_missing_site_key_is_explained(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PREDOZA_SITE_KEY", raising=False)
    app = Flask(__name__)
    predoza = Predoza(app, members=StaticMembers(), current_user=lambda: SiteUser("7"))

    with app.app_context(), pytest.raises(RuntimeError, match="PREDOZA_SITE_KEY"):
        predoza.host_sign_in()


def test_the_hub_function_shares_the_page_script_with_games() -> None:
    app = make_app(TestKeys.create(), current_user=lambda: None)

    html = app.test_client().get("/hub").get_data(as_text=True)

    assert html.count("<script") == 1
    assert html.startswith('<div class="my-6" data-predoza-hub="hb_K3v9QwLm"></div>\n<script async')
    assert '<div data-predoza-game="sf_CDSofyqv"></div>' in html
