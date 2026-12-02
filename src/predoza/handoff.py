from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Optional, Sequence, Tuple, Union

from predoza.member import MemberLookup, resolve_member
from predoza.sealer import TicketSealer

_CHALLENGE = re.compile(r"[A-Za-z0-9_-]{43}")
_GAME = re.compile(r"[A-Za-z0-9_-]{1,64}")

HeaderValue = Union[str, bytes, Sequence[Union[str, bytes]]]
Headers = Union[Mapping[str, HeaderValue], Iterable[Tuple[str, HeaderValue]]]


@dataclass(frozen=True)
class EndpointResult:
    """An HTTP answer for your framework to send as it is: status, headers and body."""

    status: int
    headers: dict[str, str]
    body: bytes = b""

    @classmethod
    def empty(cls, status: int, headers: Optional[dict[str, str]] = None) -> EndpointResult:
        return cls(status, {"Cache-Control": "no-store", **(headers or {})})

    @classmethod
    def json(cls, status: int, data: dict[str, Any]) -> EndpointResult:
        body = json.dumps(data, separators=(",", ":")).encode("utf-8")
        return cls(status, {"Cache-Control": "no-store", "Content-Type": "application/json"}, body)


def _text(value: Any) -> str:
    if isinstance(value, bytes):
        return value.decode("latin-1")
    return value if isinstance(value, str) else ""


@dataclass(frozen=True)
class HandoffInput:
    """The handoff request as your framework received it.

    ``page_origin`` is your page's own origin as the browser sees it ("https://www.example.com"): behind a
    proxy, take it from the framework's proxy-aware request.
    """

    method: str
    headers: Headers
    raw_body: Union[bytes, str]
    page_origin: str
    _normalized: dict[str, str] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        pairs = self.headers.items() if isinstance(self.headers, Mapping) else self.headers
        normalized: dict[str, str] = {}
        for name, value in pairs:
            key = _text(name).lower()
            if key in normalized:
                continue
            if isinstance(value, (list, tuple)):
                value = value[0] if value else ""
            normalized[key] = _text(value)
        object.__setattr__(self, "_normalized", normalized)

    def header(self, name: str) -> Optional[str]:
        return self._normalized.get(name.lower())


def _reject_constant(name: str) -> Any:
    raise ValueError(name)


class HandoffEndpoint:
    """The URL embed.js asks on your page's own origin (data-auth-url).

    It answers a ticket for a logged-in member, 204 for a guest, and refuses anything that isn't a
    same-origin JSON call from your own page.
    """

    def __init__(self, sealer: TicketSealer, members: MemberLookup) -> None:
        self._sealer = sealer
        self._members = members

    def handle(self, request: HandoffInput, user: Any) -> EndpointResult:
        if request.method.upper() != "POST":
            return EndpointResult.empty(405, {"Allow": "POST"})
        if not self._is_same_origin_call(request):
            return EndpointResult.empty(403)
        if not self._is_json(request):
            return EndpointResult.empty(415)
        parsed = self._parse(request.raw_body)
        if parsed is None:
            return EndpointResult.empty(400)
        member = None if user is None else resolve_member(self._members, user)
        if member is None:
            return EndpointResult.empty(204)
        challenge, game = parsed
        return EndpointResult.json(200, {"ticket": self._sealer.seal(member, challenge, game)})

    @staticmethod
    def _is_same_origin_call(request: HandoffInput) -> bool:
        fetch_site = request.header("Sec-Fetch-Site")
        return (
            request.header("X-Predoza-Handoff") == "1"
            and request.header("Origin") == request.page_origin
            and (fetch_site is None or fetch_site == "same-origin")
        )

    @staticmethod
    def _is_json(request: HandoffInput) -> bool:
        media_type = (request.header("Content-Type") or "").split(";", 1)[0].strip().lower()
        return media_type == "application/json"

    @staticmethod
    def _parse(raw_body: Union[bytes, str]) -> Optional[Tuple[str, str]]:
        try:
            text = raw_body.decode("utf-8") if isinstance(raw_body, bytes) else raw_body
            body = json.loads(text, parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            return None
        if not isinstance(body, dict):
            return None
        challenge = body.get("challenge")
        game = body.get("game")
        if (
            not isinstance(challenge, str)
            or not _CHALLENGE.fullmatch(challenge)
            or not isinstance(game, str)
            or not _GAME.fullmatch(game)
        ):
            return None
        return challenge, game
