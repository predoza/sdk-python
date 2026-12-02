from __future__ import annotations

import json
from typing import Any, Optional

import pytest

from predoza import HandoffInput, HostSignIn, Member
from predoza.testing import FakeFrame, TestKeys

from .support import NOW, ORIGIN, SiteUser, StaticMembers, frozen


@pytest.fixture
def keys() -> TestKeys:
    return TestKeys.create()


def handle(keys: TestKeys, request: HandoffInput, user: Any, members: Any = None) -> Any:
    return HostSignIn.create(keys.env_value, members or StaticMembers(), frozen(NOW)).handoff().handle(request, user)


def test_a_member_gets_a_ticket_as_json(keys: TestKeys) -> None:
    frame = FakeFrame()

    result = handle(keys, HandoffInput("POST", frame.headers(ORIGIN), frame.body(), ORIGIN), SiteUser("48213"))

    assert result.status == 200
    assert result.headers == {"Cache-Control": "no-store", "Content-Type": "application/json"}
    ticket = json.loads(result.body)["ticket"]
    assert keys.opener().open(ticket, frame.game, frame.verifier, NOW).claims["sub"] == "48213"


def test_a_banned_user_plays_as_a_guest(keys: TestKeys) -> None:
    frame = FakeFrame()

    result = handle(keys, HandoffInput("POST", frame.headers(ORIGIN), frame.body(), ORIGIN), SiteUser("48213", banned=True))

    assert (result.status, result.body) == (204, b"")


def test_a_function_can_map_members(keys: TestKeys) -> None:
    frame = FakeFrame()

    def members(user: SiteUser) -> Optional[Member]:
        return Member(user.id)

    result = handle(keys, HandoffInput("POST", frame.headers(ORIGIN), frame.body(), ORIGIN), SiteUser("7"), members)

    assert result.status == 200


def test_a_directory_returning_something_else_fails_loudly(keys: TestKeys) -> None:
    frame = FakeFrame()

    with pytest.raises(TypeError):
        handle(keys, HandoffInput("POST", frame.headers(ORIGIN), frame.body(), ORIGIN), SiteUser("7"), lambda user: {"id": "7"})


def test_other_methods_are_told_what_is_allowed(keys: TestKeys) -> None:
    result = handle(keys, HandoffInput("options", {}, b"", ORIGIN), SiteUser("1"))

    assert (result.status, result.headers) == (405, {"Cache-Control": "no-store", "Allow": "POST"})


def test_headers_come_in_any_shape_frameworks_use(keys: TestKeys) -> None:
    frame = FakeFrame()
    headers = [(name.lower().encode(), [value.encode()]) for name, value in frame.headers(ORIGIN).items()]

    result = handle(keys, HandoffInput("POST", headers, frame.body().encode(), ORIGIN), SiteUser("1"))

    assert result.status == 200


@pytest.mark.parametrize(
    "body",
    [
        '{"challenge":"%s","game":"sf_testgame"}\n' % ("A" * 43),
        '{"challenge":"%s","game":"sf_testgame","extra":{"a":1}}' % ("A" * 43),
    ],
)
def test_extra_whitespace_and_fields_are_fine(keys: TestKeys, body: str) -> None:
    result = handle(keys, HandoffInput("POST", FakeFrame().headers(ORIGIN), body, ORIGIN), SiteUser("1"))

    assert result.status == 200


@pytest.mark.parametrize(
    "body",
    [
        '{"challenge":"%s\\n","game":"sf_testgame"}' % ("A" * 43),
        '{"challenge":"%s","game":NaN}' % ("A" * 43),
        '{"challenge":"%s","game":["sf_testgame"]}' % ("A" * 43),
        '{"challenge":"%s"}' % ("A" * 43),
        "[" * 100000,
        b"\xff\xfe{}",
        '"text"',
    ],
)
def test_bodies_outside_the_protocol_are_refused(keys: TestKeys, body: Any) -> None:
    result = handle(keys, HandoffInput("POST", FakeFrame().headers(ORIGIN), body, ORIGIN), SiteUser("1"))

    assert result.status == 400


def test_a_header_given_twice_counts_once_by_its_first_value(keys: TestKeys) -> None:
    frame = FakeFrame()
    headers = [*frame.headers(ORIGIN).items(), ("Origin", "https://evil.example.net")]

    result = handle(keys, HandoffInput("POST", headers, frame.body(), ORIGIN), SiteUser("1"))

    assert result.status == 200


def test_the_origin_must_match_scheme_host_and_port(keys: TestKeys) -> None:
    frame = FakeFrame()

    result = handle(keys, HandoffInput("POST", frame.headers(ORIGIN + ":8443"), frame.body(), ORIGIN), SiteUser("1"))

    assert result.status == 403
