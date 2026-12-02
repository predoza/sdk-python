from __future__ import annotations

import hashlib
import re
from typing import NoReturn

from nacl.signing import SigningKey

from predoza import _base64url

_PREFIX = "pzsk"
_PREDOZA_KID = re.compile(r"[a-z0-9]{1,16}")
_PUBLIC_KEY_BYTES = 32
_SEED_BYTES = 32


class InvalidSiteKey(ValueError):
    pass


class SiteKey:
    """The PREDOZA_SITE_KEY value: "pzsk.{predoza key id}.{Predoza's public key}.{your site's private seed}".

    It never prints, pickles or copies its private half.
    """

    __slots__ = ("predoza_kid", "predoza_public_key", "id", "_signing_key")

    predoza_kid: str
    predoza_public_key: bytes
    id: str
    _signing_key: SigningKey

    def __init__(self, env_value: str) -> None:
        parts = env_value.strip().split(".") if isinstance(env_value, str) else []
        if len(parts) != 4 or parts[0] != _PREFIX or not _PREDOZA_KID.fullmatch(parts[1]):
            raise InvalidSiteKey(
                "PREDOZA_SITE_KEY is not a Predoza site key; copy it again from your Auto sign-in page"
            )
        predoza_public_key = _base64url.decode(parts[2])
        seed = _base64url.decode(parts[3])
        if (
            predoza_public_key is None
            or len(predoza_public_key) != _PUBLIC_KEY_BYTES
            or seed is None
            or len(seed) != _SEED_BYTES
        ):
            raise InvalidSiteKey("PREDOZA_SITE_KEY is damaged; copy it again from your Auto sign-in page")
        signing_key = SigningKey(seed)
        object.__setattr__(self, "predoza_kid", parts[1])
        object.__setattr__(self, "predoza_public_key", predoza_public_key)
        object.__setattr__(self, "id", SiteKey.id_of(bytes(signing_key.verify_key)))
        object.__setattr__(self, "_signing_key", signing_key)

    def sign(self, message: bytes) -> bytes:
        return self._signing_key.sign(message).signature

    @staticmethod
    def id_of(public_key: bytes) -> str:
        return _base64url.encode(hashlib.sha256(public_key).digest()[:12])

    def __setattr__(self, name: str, value: object) -> NoReturn:
        raise AttributeError("A site key is read-only")

    def __repr__(self) -> str:
        return f"SiteKey(id={self.id!r}, predoza_kid={self.predoza_kid!r}, secret_key='[redacted]')"

    def __reduce_ex__(self, protocol: object) -> NoReturn:
        raise TypeError("A site key is never serialized")

    def __copy__(self) -> NoReturn:
        raise TypeError("A site key is never copied")

    def __deepcopy__(self, memo: object) -> NoReturn:
        raise TypeError("A site key is never copied")
