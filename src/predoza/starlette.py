"""Starlette: the handoff route, and ``predoza_game()`` and ``predoza_hub()`` for Jinja2 templates."""

from __future__ import annotations

import inspect
from typing import Any, Awaitable, Callable, Iterable, Optional, Union

from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from predoza.embed import HANDOFF_PATH, SCRIPT_URL, EmbedSnippet
from predoza.handoff import HandoffInput
from predoza.host_sign_in import HostSignIn

__all__ = ["handoff_endpoint", "handoff_route", "install_templates", "starlette_user"]

CurrentUser = Callable[[Request], Union[Any, Awaitable[Any]]]
RefusalRule = Callable[[Request], Union[bool, Awaitable[bool]]]
HostSignInSource = Union[HostSignIn, Callable[[], HostSignIn]]
_PRINTED = "_predoza_script_printed"
METHODS = ["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]


async def _resolve(value: Any) -> Any:
    return await value if inspect.isawaitable(value) else value


def starlette_user(request: Request) -> Optional[Any]:
    """The user from Starlette's AuthenticationMiddleware, or None for a guest."""
    if "user" not in request.scope:
        return None
    user = request.user
    return user if getattr(user, "is_authenticated", False) else None


def handoff_endpoint(
    host_sign_in: HostSignInSource,
    current_user: CurrentUser = starlette_user,
    *,
    refuse_when: Iterable[RefusalRule] = (),
    page_origin: Optional[str] = None,
) -> Callable[[Request], Awaitable[Response]]:
    rules = list(refuse_when)
    resolved: list[HostSignIn] = [host_sign_in] if isinstance(host_sign_in, HostSignIn) else []

    def resolve_host_sign_in() -> HostSignIn:
        if not resolved and not isinstance(host_sign_in, HostSignIn):
            resolved.append(host_sign_in())
        return resolved[0]

    async def endpoint(request: Request) -> Response:
        body = await request.body()
        user = await _resolve(current_user(request))
        if user is not None:
            for rule in rules:
                if await _resolve(rule(request)):
                    user = None
                    break
        origin = page_origin or f"{request.url.scheme}://{request.url.netloc}"
        result = resolve_host_sign_in().handoff().handle(
            HandoffInput(request.method, request.headers, body, origin), user
        )
        return Response(result.body, status_code=result.status, headers=result.headers)

    return endpoint


def handoff_route(
    host_sign_in: HostSignInSource,
    current_user: CurrentUser = starlette_user,
    *,
    path: str = HANDOFF_PATH,
    refuse_when: Iterable[RefusalRule] = (),
    page_origin: Optional[str] = None,
) -> Route:
    endpoint = handoff_endpoint(host_sign_in, current_user, refuse_when=refuse_when, page_origin=page_origin)
    return Route(path, endpoint, methods=METHODS, name="predoza_handoff", include_in_schema=False)


def install_templates(
    templates: Any,
    *,
    handoff_url: str = HANDOFF_PATH,
    login_url: Optional[str] = None,
    register_url: Optional[str] = None,
    script_url: str = SCRIPT_URL,
) -> None:
    """Adds ``predoza_game()`` and ``predoza_hub()`` to a Jinja2Templates (or jinja2.Environment) whose renders get ``request``."""
    from jinja2 import pass_context
    from markupsafe import Markup

    environment = getattr(templates, "env", templates)

    def embed(
        context: Any,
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
        snippet = EmbedSnippet(handoff_url, login_url, register_url, script_url)
        element = snippet.hub_element if kind == "hub" else snippet.element
        html = element(public_id, lang, title, theme, css_class)
        request = context.get("request")
        state = getattr(request, "state", None)
        if state is None or not getattr(state, _PRINTED, False):
            if state is not None:
                setattr(state, _PRINTED, True)
            html += "\n" + snippet.script()
        return Markup(html)

    @pass_context
    def predoza_game(
        context: Any,
        game: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        **options: Any,
    ) -> Markup:
        return embed(context, "game", game, lang, title, theme, options)

    @pass_context
    def predoza_hub(
        context: Any,
        hub: str,
        lang: Optional[str] = None,
        title: Optional[str] = None,
        theme: Optional[str] = None,
        **options: Any,
    ) -> Markup:
        return embed(context, "hub", hub, lang, title, theme, options)

    environment.globals["predoza_game"] = predoza_game
    environment.globals["predoza_hub"] = predoza_hub
