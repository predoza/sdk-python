from __future__ import annotations

import json
import secrets
from typing import Any, Callable

from nacl.public import PublicKey, SealedBox

from predoza import _base64url
from predoza._version import SDK
from predoza.member import Member
from predoza.site_key import SiteKey

Clock = Callable[[], float]


def encode_claims(claims: dict[str, Any]) -> bytes:
    return json.dumps(claims, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


class TicketSealer:
    """Builds tickets: the member's claims signed with your site key, then sealed to Predoza's public key."""

    def __init__(self, site_key: SiteKey, clock: Clock, sdk: str = SDK) -> None:
        self._site_key = site_key
        self._clock = clock
        self._sdk = sdk
        self._box = SealedBox(PublicKey(site_key.predoza_public_key))

    def seal(self, member: Member, challenge: str, game: str) -> str:
        return self._seal_claims(
            {
                **self._base_claims(),
                "sub": member.id,
                "nickname": member.nickname,
                "locale": member.locale,
                "email": member.confirmed_email,
                "challenge": challenge,
                "game": game,
                "iat": self._now(),
                "sdk": self._sdk,
            }
        )

    def seal_check(self) -> str:
        """A ticket for Predoza's setup check: it names no member and can't sign anyone in."""
        return self._seal_claims({**self._base_claims(), "check": True, "iat": self._now(), "sdk": self._sdk})

    def _seal_claims(self, claims: dict[str, Any]) -> str:
        payload = encode_claims(claims)
        sealed = self._box.encrypt(self._site_key.sign(payload) + payload)
        return f"v1.{self._site_key.predoza_kid}.{_base64url.encode(bytes(sealed))}"

    def _base_claims(self) -> dict[str, Any]:
        return {"v": 1, "jti": _base64url.encode(secrets.token_bytes(16)), "sk": self._site_key.id}

    def _now(self) -> int:
        return int(self._clock())
