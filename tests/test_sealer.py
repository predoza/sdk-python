from __future__ import annotations

import base64
import time

import pytest

from predoza import SDK, HostSignIn, Member
from predoza.testing import FakeFrame, TestKeys, TicketRefused

from .support import NOW, frozen


def test_a_ticket_carries_the_member_signed_and_sealed_for_predoza() -> None:
    keys = TestKeys.create()
    frame = FakeFrame()
    sealer = HostSignIn.create(keys.env_value, clock=frozen(NOW)).sealer

    ticket = sealer.seal(Member("01JD3QW7T0XGZ8F5N2K4M6P9RA", "Łukasz K", "pt_BR", "lukasz@example.com"), frame.challenge, frame.game)
    claims = keys.opener().open(ticket, frame.game, frame.verifier, NOW).claims

    assert claims == {
        "v": 1,
        "jti": claims["jti"],
        "sk": HostSignIn.create(keys.env_value).site_key.id,
        "sub": "01JD3QW7T0XGZ8F5N2K4M6P9RA",
        "nickname": "Łukasz K",
        "locale": "pt_BR",
        "email": "lukasz@example.com",
        "challenge": frame.challenge,
        "game": frame.game,
        "iat": NOW,
        "sdk": SDK,
    }
    assert len(claims["jti"]) == 22
    assert SDK == "python/1.0.0"
    assert len(ticket) < 4096


def test_every_ticket_is_different_and_unreadable_without_predozas_key() -> None:
    keys = TestKeys.create()
    frame = FakeFrame()
    sealer = HostSignIn.create(keys.env_value).sealer
    member = Member("48213", "catenaccio", None, "cat@example.com")

    first = sealer.seal(member, frame.challenge, frame.game)
    second = sealer.seal(member, frame.challenge, frame.game)

    assert first != second
    sealed = first.split(".")[2]
    assert b"cat@example.com" not in base64.urlsafe_b64decode(sealed + "=" * (-len(sealed) % 4))


def test_another_sites_key_is_refused() -> None:
    frame = FakeFrame()
    ticket = HostSignIn.create(TestKeys.create().env_value).sealer.seal(Member("1"), frame.challenge, frame.game)

    with pytest.raises(TicketRefused) as refused:
        TestKeys.create().opener().open(ticket, frame.game, frame.verifier, int(time.time()))

    assert refused.value.reason == "not_for_predoza"


def test_a_check_ticket_names_no_member() -> None:
    keys = TestKeys.create()

    claims = keys.opener().check(HostSignIn.create(keys.env_value).sealer.seal_check(), int(time.time())).claims

    assert claims["check"] is True
    assert "sub" not in claims


@pytest.mark.parametrize("member_id", ["email:cat@example.com", "", "x" * 65, "48213\n", 48213])
def test_an_id_outside_the_protocol_is_refused_before_any_ticket_is_made(member_id: object) -> None:
    with pytest.raises(ValueError):
        Member(member_id)  # type: ignore[arg-type]


def test_text_fields_must_be_strings() -> None:
    with pytest.raises(TypeError):
        Member("1", nickname=7)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        Member("1", nickname="\ud800")
