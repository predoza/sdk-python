from __future__ import annotations

import time
from typing import Any, Optional

import pytest
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from fastapi.testclient import TestClient
from jinja2 import DictLoader, Environment
from starlette.applications import Starlette

from predoza import HostSignIn
from predoza.fastapi import handoff_router, install_templates
from predoza.starlette import handoff_route
from predoza.testing import FakeFrame, TestKeys

from .support import ORIGIN, SiteUser, StaticMembers


def post(app: Any, frame: FakeFrame, origin: str = ORIGIN, method: str = "POST") -> Any:
    client = TestClient(app, base_url="https://www.example.com")
    return client.request(method, "/predoza/handoff", content=frame.body(), headers=frame.headers(origin))


async def async_user(request: Request) -> Optional[SiteUser]:
    member = request.cookies.get("member")
    return SiteUser(member) if member else None


def test_a_logged_in_member_gets_a_ticket_and_a_guest_gets_nothing() -> None:
    keys = TestKeys.create()
    frame = FakeFrame()
    app = FastAPI()
    app.include_router(handoff_router(lambda: HostSignIn.create(keys.env_value, StaticMembers()), async_user))
    client = TestClient(app, base_url="https://www.example.com")

    client.cookies.set("member", "48213")
    response = client.post("/predoza/handoff", content=frame.body(), headers=frame.headers(ORIGIN))
    client.cookies.clear()
    guest = client.post("/predoza/handoff", content=frame.body(), headers=frame.headers(ORIGIN))

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    claims = keys.opener().open(response.json()["ticket"], frame.game, frame.verifier, int(time.time())).claims
    assert claims["sub"] == "48213"
    assert (guest.status_code, guest.content, guest.headers["cache-control"]) == (204, b"", "no-store")
    assert "/predoza/handoff" not in app.openapi()["paths"]


def test_refusal_rules_may_be_async() -> None:
    keys = TestKeys.create()

    async def impersonating(request: Request) -> bool:
        return True

    app = FastAPI()
    app.include_router(handoff_router(HostSignIn.create(keys.env_value, StaticMembers()), lambda request: SiteUser("7"), refuse_when=[impersonating]))

    assert post(app, FakeFrame()).status_code == 204


def test_another_site_and_other_methods_are_refused() -> None:
    app = FastAPI()
    app.include_router(handoff_router(HostSignIn.create(TestKeys.create().env_value, StaticMembers()), lambda request: SiteUser("7")))

    assert post(app, FakeFrame(), "https://evil.example.net").status_code == 403
    assert post(app, FakeFrame(), "http://www.example.com").status_code == 403
    for method in ("GET", "OPTIONS"):
        response = post(app, FakeFrame(), method=method)
        assert (response.status_code, response.headers["allow"], response.headers["cache-control"]) == (405, "POST", "no-store")


def test_without_current_user_starlettes_authenticated_user_is_used() -> None:
    from starlette.authentication import AuthCredentials, AuthenticationBackend, SimpleUser
    from starlette.middleware import Middleware
    from starlette.middleware.authentication import AuthenticationMiddleware

    class Backend(AuthenticationBackend):
        async def authenticate(self, conn: Any) -> Any:
            return AuthCredentials(["authenticated"]), SimpleUser("48213")

    def members(user: Any) -> Any:
        from predoza import Member

        return Member(user.username)

    keys = TestKeys.create()
    app = Starlette(
        routes=[handoff_route(HostSignIn.create(keys.env_value, members))],
        middleware=[Middleware(AuthenticationMiddleware, backend=Backend())],
    )

    assert post(app, FakeFrame()).status_code == 200
    assert post(Starlette(routes=[handoff_route(HostSignIn.create(keys.env_value, members))]), FakeFrame()).status_code == 204


def test_templates_print_the_script_once_per_page(tmp_path: Any) -> None:
    (tmp_path / "game.html").write_text('{{ predoza_game("sf_CDSofyqv") }} {{ predoza_game("sf_another1", lang="pl", class="my-6") }}')
    templates = Jinja2Templates(directory=str(tmp_path))
    install_templates(templates, login_url="/login", register_url="/register")
    app = FastAPI()

    @app.get("/game", response_class=HTMLResponse)
    def game(request: Request) -> Any:
        return templates.TemplateResponse(request, "game.html")

    html = TestClient(app).get("/game").text

    assert html.count("<script") == 1
    assert 'data-auth-url="/predoza/handoff" data-login-url="/login" data-register-url="/register"' in html
    assert '<div class="my-6" data-predoza-game="sf_another1" data-lang="pl"></div>' in html


def test_templates_without_a_request_print_the_script_each_time() -> None:
    environment = Environment(loader=DictLoader({"t": '{{ predoza_game("a") }}'}), autoescape=True)
    install_templates(environment)

    assert environment.get_template("t").render().count("<script") == 1


def test_unknown_template_options_fail_loudly() -> None:
    environment = Environment(loader=DictLoader({"t": '{{ predoza_game("a", colour="red") }}'}), autoescape=True)
    install_templates(environment)

    with pytest.raises(TypeError, match="colour"):
        environment.get_template("t").render()


def test_templates_embed_a_hub_with_the_same_script(tmp_path: Any) -> None:
    (tmp_path / "hub.html").write_text('{{ predoza_hub("hb_K3v9QwLm", title="All games") }} {{ predoza_game("sf_CDSofyqv") }}')
    templates = Jinja2Templates(directory=str(tmp_path))
    install_templates(templates)
    app = FastAPI()

    @app.get("/hub", response_class=HTMLResponse)
    def hub(request: Request) -> Any:
        return templates.TemplateResponse(request, "hub.html")

    html = TestClient(app).get("/hub").text

    assert html.count("<script") == 1
    assert html.startswith('<div data-predoza-hub="hb_K3v9QwLm" data-title="All games"></div>\n<script async')
    assert '<div data-predoza-game="sf_CDSofyqv"></div>' in html
