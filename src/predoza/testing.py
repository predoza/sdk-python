"""Helpers for testing your handoff route without Predoza.

    keys = TestKeys.create()
    frame = FakeFrame()
    ticket = ...  # what your handoff route answered
    claims = keys.opener().open(ticket, frame.game, frame.verifier, int(time.time())).claims
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Optional

from nacl.exceptions import BadSignatureError, CryptoError
from nacl.public import PrivateKey, SealedBox
from nacl.signing import SigningKey, VerifyKey

from predoza import _base64url
from predoza.site_key import SiteKey

__all__ = ["FakeFrame", "OpenedTicket", "TestKeys", "TicketOpener", "TicketRefused"]

_FORMAT = re.compile(r"v1\.([a-z0-9]{1,16})\.([A-Za-z0-9_-]{100,4096})")
_SIGNATURE_BYTES = 64
_MAX_AGE_SECONDS = 90
_MAX_EARLY_SECONDS = 30
_SPENT_SECONDS = 120
_MAX_DEPTH = 4
_ENVELOPE = {
    "jti": re.compile(r"[A-Za-z0-9_-]{22}"),
    "sk": re.compile(r"[A-Za-z0-9_-]{16}"),
    "sdk": re.compile(r"[a-z0-9-]{1,16}/[0-9A-Za-z.+-]{1,32}"),
}
_MEMBER = {
    "sub": re.compile(r"[A-Za-z0-9_-]{1,64}"),
    "challenge": re.compile(r"[A-Za-z0-9_-]{43}"),
    "game": re.compile(r"[A-Za-z0-9_-]{1,64}"),
}


class TicketRefused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(f"Ticket refused: {reason}")
        self.reason = reason


@dataclass(frozen=True)
class OpenedTicket:
    claims: dict[str, Any]
    site_key_id: str
    issued_at: int
    claims_json: bytes


def _is_int(value: Any) -> bool:
    return type(value) is int


def _depth(value: Any) -> int:
    if isinstance(value, dict):
        return 1 + max((_depth(item) for item in value.values()), default=0)
    if isinstance(value, list):
        return 1 + max((_depth(item) for item in value), default=0)
    return 0


def _reject_constant(name: str) -> Any:
    raise ValueError(name)


class TicketOpener:
    """Opens tickets the way Predoza does, for tests only: it needs Predoza's secret key.

    With ``single_use`` it also refuses a ticket id seen in the last 120 s as ``replayed``, as Predoza does.
    """

    def __init__(
        self,
        predoza_secret_keys: Mapping[str, bytes],
        site_public_keys: Iterable[bytes],
        single_use: bool = False,
    ) -> None:
        self._boxes = {kid: SealedBox(PrivateKey(bytes(secret))) for kid, secret in predoza_secret_keys.items()}
        self._site_keys: dict[str, VerifyKey] = {}
        for public_key in site_public_keys:
            if len(public_key) != 32:
                raise ValueError("A site public key is 32 bytes")
            self._site_keys[SiteKey.id_of(bytes(public_key))] = VerifyKey(bytes(public_key))
        self._single_use = single_use
        self._spent: dict[str, int] = {}

    def open(self, ticket: str, game: str, verifier: str, now: int) -> OpenedTicket:
        opened = self._unseal(ticket)
        claims = opened.claims
        if claims.get("check") is True:
            raise TicketRefused("malformed")
        for key, pattern in _MEMBER.items():
            value = claims.get(key)
            if not isinstance(value, str) or not pattern.fullmatch(value):
                raise TicketRefused("malformed")
        if claims["game"] != game:
            raise TicketRefused("wrong_game")
        expected = _base64url.encode(hashlib.sha256(verifier.encode("utf-8")).digest())
        if not hmac.compare_digest(claims["challenge"], expected):
            raise TicketRefused("verifier_mismatch")
        self._ensure_fresh(opened.issued_at, now)
        self._spend(claims["jti"], now)
        return opened

    def check(self, ticket: str, now: int) -> OpenedTicket:
        opened = self._unseal(ticket)
        if opened.claims.get("check") is not True:
            raise TicketRefused("malformed")
        self._ensure_fresh(opened.issued_at, now)
        return opened

    def _unseal(self, ticket: str) -> OpenedTicket:
        match = _FORMAT.fullmatch(ticket) if isinstance(ticket, str) else None
        if match is None:
            raise TicketRefused("malformed")
        box = self._boxes.get(match.group(1))
        if box is None:
            raise TicketRefused("unknown_predoza_key")
        sealed = _base64url.decode(match.group(2))
        try:
            opened = box.decrypt(sealed) if sealed is not None else b""
        except (CryptoError, ValueError, TypeError):
            opened = b""
        if len(opened) <= _SIGNATURE_BYTES:
            raise TicketRefused("not_for_predoza")
        signature, claims_json = opened[:_SIGNATURE_BYTES], opened[_SIGNATURE_BYTES:]
        claims = self._claims(claims_json)
        issued_at = claims.get("iat")
        version = claims.get("v")
        if not (_is_int(version) and version == 1) or type(issued_at) is not int:
            raise TicketRefused("malformed")
        for key, pattern in _ENVELOPE.items():
            value = claims.get(key)
            if not isinstance(value, str) or not pattern.fullmatch(value):
                raise TicketRefused("malformed")
        verify_key = self._site_keys.get(claims["sk"])
        if verify_key is None:
            raise TicketRefused("unknown_site_key")
        try:
            verify_key.verify(claims_json, signature)
        except BadSignatureError:
            raise TicketRefused("bad_signature") from None
        return OpenedTicket(claims, claims["sk"], issued_at, claims_json)

    @staticmethod
    def _claims(claims_json: bytes) -> dict[str, Any]:
        try:
            decoded = json.loads(claims_json.decode("utf-8"), parse_constant=_reject_constant)
        except (ValueError, RecursionError):
            raise TicketRefused("malformed") from None
        if not isinstance(decoded, dict) or _depth(decoded) > _MAX_DEPTH:
            raise TicketRefused("malformed")
        return decoded

    @staticmethod
    def _ensure_fresh(issued_at: int, now: int) -> None:
        if issued_at < now - _MAX_AGE_SECONDS:
            raise TicketRefused("expired")
        if issued_at > now + _MAX_EARLY_SECONDS:
            raise TicketRefused("not_yet_valid")

    def _spend(self, jti: str, now: int) -> None:
        if not self._single_use:
            return
        self._spent = {key: at for key, at in self._spent.items() if at > now - _SPENT_SECONDS}
        if jti in self._spent:
            raise TicketRefused("replayed")
        self._spent[jti] = now


class TestKeys:
    """A throwaway Predoza key and site key for your own tests.

    Use ``env_value`` as PREDOZA_SITE_KEY and ``opener()`` to read the tickets your handoff route answers.
    """

    __test__ = False

    KID = "test"

    def __init__(self, env_value: str, predoza_secret_key: bytes, site_public_key: bytes) -> None:
        self.env_value = env_value
        self._predoza_secret_key = predoza_secret_key
        self._site_public_key = site_public_key

    @classmethod
    def create(cls) -> TestKeys:
        predoza = PrivateKey.generate()
        seed = secrets.token_bytes(32)
        env_value = ".".join(
            ["pzsk", cls.KID, _base64url.encode(bytes(predoza.public_key)), _base64url.encode(seed)]
        )
        return cls(env_value, bytes(predoza), bytes(SigningKey(seed).verify_key))

    def opener(self, single_use: bool = False) -> TicketOpener:
        return TicketOpener({self.KID: self._predoza_secret_key}, [self._site_public_key], single_use)

    def __repr__(self) -> str:
        return "TestKeys(kid='test')"


class FakeFrame:
    """What the game frame does before asking your handoff route: a PKCE pair, and the request embed.js sends."""

    def __init__(self, game: str = "sf_testgame", verifier: Optional[str] = None) -> None:
        self.game = game
        self.verifier = verifier or _base64url.encode(secrets.token_bytes(32))
        self.challenge = _base64url.encode(hashlib.sha256(self.verifier.encode("utf-8")).digest())

    def headers(self, page_origin: str) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Origin": page_origin,
            "Sec-Fetch-Site": "same-origin",
            "X-Predoza-Handoff": "1",
        }

    def body(self) -> str:
        return json.dumps({"challenge": self.challenge, "game": self.game}, separators=(",", ":"))
