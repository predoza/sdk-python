"""FastAPI: the handoff route as an APIRouter, and ``predoza_game()`` and ``predoza_hub()`` for Jinja2 templates."""

from __future__ import annotations

from typing import Iterable, Optional

from fastapi import APIRouter

from predoza.embed import HANDOFF_PATH
from predoza.starlette import (
    METHODS,
    CurrentUser,
    HostSignInSource,
    RefusalRule,
    handoff_endpoint,
    install_templates,
    starlette_user,
)

__all__ = ["handoff_router", "install_templates", "starlette_user"]


def handoff_router(
    host_sign_in: HostSignInSource,
    current_user: CurrentUser = starlette_user,
    *,
    path: str = HANDOFF_PATH,
    refuse_when: Iterable[RefusalRule] = (),
    page_origin: Optional[str] = None,
) -> APIRouter:
    """A router with ``POST /predoza/handoff``. Every method reaches it, so other methods get 405 with no-store."""
    router = APIRouter()
    router.add_route(
        path,
        handoff_endpoint(host_sign_in, current_user, refuse_when=refuse_when, page_origin=page_origin),
        methods=METHODS,
        name="predoza_handoff",
        include_in_schema=False,
    )
    return router
