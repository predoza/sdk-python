"""Flask extension: the handoff route as a blueprint, ``predoza_game()`` and ``predoza_hub()`` in Jinja templates."""

from __future__ import annotations

import os
from typing import Any, Callable, Iterable, Optional

from flask import Blueprint, Flask, Request, Response, current_app, g, request, url_for
from markupsafe import Markup

from predoza.embed import HANDOFF_PATH, SCRIPT_URL, EmbedSnippet
from predoza.handoff import HandoffInput
from predoza.host_sign_in import CHECK_URL, ENV_VARIABLE, HostSignIn
from predoza.member import MemberLookup

__all__ = ["Predoza"]

RefusalRule = Callable[[Request], bool]
_METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
_PRINTED = "_predoza_script_printed"


def _flask_login_user() -> Optional[Any]:
    try:
        from flask_login import current_user
    except ImportError:
        raise RuntimeError(
            "Pass current_user= to Predoza(), or install Flask-Login to use its current_user"
        ) from None
    if not getattr(current_user, "is_authenticated", False):
        return None
    return current_user._get_current_object()


class Predoza:
    """Adds ``POST /predoza/handoff`` and the ``predoza_game()`` and ``predoza_hub()`` template functions to a Flask app.

        predoza = Predoza(app, members=Members())
    """

    def __init__(
        self,
        app: Optional[Flask] = None,
        *,
        members: MemberLookup,
        site_key: Optional[str] = None,
        current_user: Optional[Callable[[], Optional[Any]]] = None,
        handoff_path: str = HANDOFF_PATH,
        login_url: Optional[str] = None,
        register_url: Optional[str] = None,
        refuse_when: Iterable[RefusalRule] = (),
        check_url: str = CHECK_URL,
        script_url: str = SCRIPT_URL,
    ) -> None:
        self.members = members
        self.site_key = site_key
        self.current_user = current_user or _flask_login_user
        self.login_url = login_url
        self.register_url = register_url
        self.refuse_when = list(refuse_when)
        self.check_url = check_url
        self.script_url = script_url
        self.blueprint = Blueprint("predoza", __name__)
        self.blueprint.add_url_rule(
            handoff_path, "handoff", self._handoff, methods=_METHODS, provide_automatic_options=False
        )
        self.blueprint.before_app_request(self._exempt_from_csrf)
        if app is not None:
            self.init_app(app)

    def init_app(self, app: Flask) -> None:
        app.register_blueprint(self.blueprint)
        app.extensions["predoza"] = self
        app.jinja_env.globals["predoza_game"] = self.game
        app.jinja_env.globals["predoza_hub"] = self.hub
        self._exempt_from_csrf(app)

    def host_sign_in(self) -> HostSignIn:
        state = current_app.extensions.setdefault("predoza_host_sign_in", {})
        if id(self) not in state:
            value = self.site_key or current_app.config.get(ENV_VARIABLE) or os.environ.get(ENV_VARIABLE, "")
            if not value:
                raise RuntimeError(
                    "Set PREDOZA_SITE_KEY: create a site key on the Auto sign-in page of the Predoza client panel"
                )
            state[id(self)] = HostSignIn.create(value, self.members, check_url=self.check_url)
        return state[id(self)]  # type: ignore[no-any-return]

    def user(self) -> Optional[Any]:
        user = self.current_user()
        if user is None:
            return None
        current_request = request._get_current_object()  # type: ignore[attr-defined]
        if any(rule(current_request) for rule in self.refuse_when):
            return None
        return user

    def game(
        self,
        game: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        **options: Any,
    ) -> Markup:
        return self._embed("game", game, lang, title, theme, options)

    def hub(
        self,
        hub: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        **options: Any,
    ) -> Markup:
        return self._embed("hub", hub, lang, title, theme, options)

    def _embed(
        self,
        kind: str,
        public_id: str,
        lang: Optional[str],
        title: Optional[str],
        theme: Optional[str],
        options: dict[str, Any],
    ) -> Markup:
        css_class = options.pop("class", None) or options.pop("css_class", None)
        if options:
            raise TypeError(f"predoza_{kind}() got unknown options: {', '.join(sorted(options))}")
        snippet = EmbedSnippet(
            url_for("predoza.handoff"), self._url(self.login_url), self._url(self.register_url), self.script_url
        )
        element = snippet.hub_element if kind == "hub" else snippet.element
        html = element(public_id, lang, title, theme, css_class)
        if not g.get(_PRINTED, False):
            setattr(g, _PRINTED, True)
            html += "\n" + snippet.script()
        return Markup(html)

    @staticmethod
    def _url(value: Optional[str]) -> Optional[str]:
        if not value or value.startswith("/") or "://" in value:
            return value
        return url_for(value)

    def _handoff(self) -> Response:
        result = self.host_sign_in().handoff().handle(
            HandoffInput(
                request.method,
                request.headers,
                request.get_data(cache=False),
                f"{request.scheme}://{request.host}",
            ),
            self.user(),
        )
        response = Response(result.body, status=result.status, headers=result.headers)
        if "Content-Type" not in result.headers:
            del response.headers["Content-Type"]
        return response

    def _exempt_from_csrf(self, app: Optional[Flask] = None) -> None:
        csrf = (app or current_app).extensions.get("csrf")
        if csrf is not None and hasattr(csrf, "exempt"):
            csrf.exempt(self.blueprint)
