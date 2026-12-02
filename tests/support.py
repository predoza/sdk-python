from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

from predoza import Member
from predoza.doctor import HttpResponse

NOW = 1763290000
ORIGIN = "https://www.example.com"
VECTORS: dict[str, Any] = json.loads((Path(__file__).parent / "fixtures" / "vectors.json").read_text("utf-8"))


def frozen(timestamp: int) -> Callable[[], float]:
    return lambda: float(timestamp)


@dataclass
class SiteUser:
    id: str
    nickname: Optional[str] = "catenaccio"
    email_confirmed: bool = True
    banned: bool = False
    is_authenticated: bool = True


class StaticMembers:
    def member_for(self, user: Any) -> Optional[Member]:
        if not isinstance(user, SiteUser) or user.banned:
            return None
        return Member(user.id, user.nickname, "pl", "cat@example.com" if user.email_confirmed else None)


@dataclass
class FakeTransport:
    answer: Callable[[str, str, dict[str, str], bytes], HttpResponse]
    sent: list[dict[str, Any]] = field(default_factory=list)

    def send(
        self, method: str, url: str, headers: Optional[dict[str, str]] = None, body: bytes = b""
    ) -> HttpResponse:
        self.sent.append({"method": method, "url": url, "headers": headers or {}, "body": body})
        return self.answer(method, url, headers or {}, body)
