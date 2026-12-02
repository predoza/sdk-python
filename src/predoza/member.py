from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Optional, Protocol, Union, runtime_checkable

_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")


@dataclass(frozen=True)
class Member:
    """A member of your site as the game sees them.

    ``id`` is your site's permanent id for the member (1-64 letters, digits, "_" or "-"), never an email
    address. Pass ``confirmed_email`` only once your site has confirmed it: Predoza keys accounts by address.
    """

    id: str
    nickname: Optional[str] = None
    locale: Optional[str] = None
    confirmed_email: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.id, str) or not _ID.fullmatch(self.id):
            raise ValueError(
                'A member id is 1-64 letters, digits, "_" or "-"; map other ids before passing them'
            )
        for name in ("nickname", "locale", "confirmed_email"):
            value = getattr(self, name)
            if value is None:
                continue
            if not isinstance(value, str):
                raise TypeError(f"Member.{name} is a string or None")
            try:
                value.encode("utf-8")
            except UnicodeEncodeError:
                raise ValueError(f"Member.{name} is not valid text") from None


@runtime_checkable
class MemberDirectory(Protocol):
    """Your site's rule for who plays signed in.

    Return None for anyone who should play as a guest: a disabled or banned account, a shared guest
    account, or staff impersonating a member.
    """

    def member_for(self, user: Any) -> Optional[Member]: ...


MemberLookup = Union[MemberDirectory, Callable[[Any], Optional[Member]]]


def resolve_member(members: MemberLookup, user: Any) -> Optional[Member]:
    member = members.member_for(user) if isinstance(members, MemberDirectory) else members(user)
    if member is not None and not isinstance(member, Member):
        raise TypeError("A MemberDirectory returns a predoza.Member or None")
    return member
