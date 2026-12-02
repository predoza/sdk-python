from __future__ import annotations

import os
import time
from typing import Optional

from predoza._version import SDK
from predoza.handoff import HandoffEndpoint
from predoza.member import MemberLookup
from predoza.sealer import Clock, TicketSealer
from predoza.site_key import InvalidSiteKey, SiteKey

CHECK_URL = "https://play.predoza.com/v1/host-sign-in/check"
ENV_VARIABLE = "PREDOZA_SITE_KEY"


def _no_member(user: object) -> None:
    return None


class HostSignIn:
    """Everything your site needs for Predoza auto sign-in, built from PREDOZA_SITE_KEY and your members.

        host_sign_in = HostSignIn.from_env(Members())
        result = host_sign_in.handoff().handle(request, current_user)
    """

    CHECK_URL = CHECK_URL

    def __init__(
        self,
        site_key: SiteKey,
        members: MemberLookup,
        clock: Clock = time.time,
        check_url: str = CHECK_URL,
        sdk: str = SDK,
    ) -> None:
        self._site_key = site_key
        self._members = members
        self._clock = clock
        self._check_url = check_url
        self._sealer = TicketSealer(site_key, clock, sdk)

    @classmethod
    def create(
        cls,
        site_key: str,
        members: Optional[MemberLookup] = None,
        clock: Optional[Clock] = None,
        check_url: str = CHECK_URL,
    ) -> HostSignIn:
        return cls(SiteKey(site_key), members or _no_member, clock or time.time, check_url)

    @classmethod
    def from_env(
        cls,
        members: Optional[MemberLookup] = None,
        clock: Optional[Clock] = None,
        check_url: str = CHECK_URL,
    ) -> HostSignIn:
        value = os.environ.get(ENV_VARIABLE, "")
        if not value.strip():
            raise InvalidSiteKey(
                "PREDOZA_SITE_KEY is not set: create a site key on the Auto sign-in page of the Predoza client panel"
            )
        return cls.create(value, members, clock, check_url)

    def handoff(self) -> HandoffEndpoint:
        return HandoffEndpoint(self._sealer, self._members)

    @property
    def sealer(self) -> TicketSealer:
        return self._sealer

    @property
    def site_key(self) -> SiteKey:
        return self._site_key

    @property
    def clock(self) -> Clock:
        return self._clock

    @property
    def check_url(self) -> str:
        return self._check_url
