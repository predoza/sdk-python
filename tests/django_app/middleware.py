from __future__ import annotations

from typing import Callable

from django.contrib.auth.models import AnonymousUser
from django.http import HttpRequest, HttpResponse

from tests.support import SiteUser


class FakeAuthentication:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        member = request.COOKIES.get("member")
        user = SiteUser(member) if member else AnonymousUser()
        if request.COOKIES.get("hijacked"):
            user.is_hijacked = True
        if request.COOKIES.get("impersonator"):
            request.impersonator = SiteUser("staff")  # type: ignore[attr-defined]
        request.user = user  # type: ignore[assignment]
        return self.get_response(request)
