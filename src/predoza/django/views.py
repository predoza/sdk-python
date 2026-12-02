from __future__ import annotations

from typing import Any, Optional

from django.http import HttpRequest, HttpResponse
from django.views.decorators.csrf import csrf_exempt

from predoza.django.conf import host_sign_in, refusal_rules
from predoza.handoff import HandoffInput


def _is_impersonated(request: HttpRequest) -> bool:
    if getattr(request.user, "is_hijacked", False):
        return True
    if getattr(request, "impersonator", None) is not None:
        return True
    session = getattr(request, "session", None)
    return bool(session is not None and session.get("hijack_history"))


def current_user(request: HttpRequest) -> Optional[Any]:
    user = getattr(request, "user", None)
    if user is None or not getattr(user, "is_authenticated", False):
        return None
    if _is_impersonated(request) or any(rule(request) for rule in refusal_rules()):
        return None
    return user


@csrf_exempt
def handoff(request: HttpRequest) -> HttpResponse:
    page_origin = f"{request.scheme}://{request.get_host()}"
    result = host_sign_in().handoff().handle(
        HandoffInput(request.method or "GET", request.headers, request.body, page_origin),
        current_user(request),
    )
    response = HttpResponse(result.body, status=result.status)
    if "Content-Type" not in result.headers:
        del response["Content-Type"]
    for name, value in result.headers.items():
        response[name] = value
    return response
