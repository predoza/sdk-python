from __future__ import annotations

import hashlib
import json
from typing import Any

import pytest
from nacl.public import PrivateKey, SealedBox

from predoza import HandoffInput, HostSignIn, Member, SiteKey, _base64url
from predoza.sealer import encode_claims
from predoza.testing import TicketOpener, TicketRefused

from .support import VECTORS, SiteUser, StaticMembers, frozen


def opener(single_use: bool = False) -> TicketOpener:
    predoza = VECTORS["predoza_keys"][0]
    return TicketOpener(
        {predoza["kid"]: _base64url.decode(predoza["secret_key"]) or b""},
        [_base64url.decode(VECTORS["site_key"]["public_key"]) or b""],
        single_use,
    )


def outcome(action: Any) -> dict[str, Any]:
    try:
        return action()
    except TicketRefused as refused:
        return {"ok": False, "reason": refused.reason}


def unseal(ticket: str) -> bytes:
    secret = _base64url.decode(VECTORS["predoza_keys"][0]["secret_key"]) or b""
    return SealedBox(PrivateKey(secret)).decrypt(_base64url.decode(ticket.split(".")[2]) or b"")


def test_the_site_key_from_the_env_value_has_the_vectors_id() -> None:
    site_key = SiteKey(VECTORS["site_key"]["env_value"])

    assert site_key.id == VECTORS["site_key"]["key_id"]
    assert site_key.predoza_kid == VECTORS["predoza_keys"][0]["kid"]
    assert _base64url.encode(site_key.predoza_public_key) == VECTORS["predoza_keys"][0]["public_key"]
    assert SiteKey.id_of(_base64url.decode(VECTORS["site_key"]["public_key"]) or b"") == VECTORS["site_key"]["key_id"]


def test_the_pkce_pair_matches() -> None:
    verifier = VECTORS["pkce"]["verifier"]

    assert _base64url.encode(hashlib.sha256(verifier.encode()).digest()) == VECTORS["pkce"]["challenge"]


@pytest.mark.parametrize("case", VECTORS["open"], ids=[case["name"] for case in VECTORS["open"]])
def test_the_opener_agrees_with_predoza(case: dict[str, Any]) -> None:
    def action() -> dict[str, Any]:
        opened = opener().open(case["ticket"], VECTORS["game"], case["verifier"], VECTORS["now"])
        assert list(opened.claims) == list(case["expect"]["claims"])
        return {"ok": True, "claims": opened.claims}

    assert outcome(action) == case["expect"]


@pytest.mark.parametrize("case", VECTORS["check"], ids=[case["name"] for case in VECTORS["check"]])
def test_the_opener_answers_checks_like_predoza(case: dict[str, Any]) -> None:
    def action() -> dict[str, Any]:
        return {"ok": True, "site_key": opener().check(case["ticket"], VECTORS["now"]).site_key_id}

    assert outcome(action) == case["expect"]


def test_a_ticket_is_accepted_once() -> None:
    replay = VECTORS["replay"]
    single_use = opener(single_use=True)

    results = [
        outcome(lambda: {"ok": True} if single_use.open(replay["ticket"], VECTORS["game"], replay["verifier"], VECTORS["now"]) else {})
        for _ in replay["expect"]
    ]

    assert ["ok" if result["ok"] else result["reason"] for result in results] == replay["expect"]


@pytest.mark.parametrize(
    "case", [case for case in VECTORS["open"] if case["expect"]["ok"]], ids=lambda case: case["name"]
)
def test_claims_and_signatures_are_reproduced_byte_for_byte(case: dict[str, Any]) -> None:
    plain = unseal(case["ticket"])
    signature, claims_json = plain[:64], plain[64:]

    assert encode_claims(json.loads(claims_json)) == claims_json
    assert SiteKey(VECTORS["site_key"]["env_value"]).sign(claims_json) == signature


@pytest.mark.parametrize("case", VECTORS["handoff"], ids=[case["name"] for case in VECTORS["handoff"]])
def test_the_handoff_endpoint_answers_every_request_as_the_spec_says(case: dict[str, Any]) -> None:
    host_sign_in = HostSignIn.create(VECTORS["site_key"]["env_value"], StaticMembers(), frozen(VECTORS["now"]))

    result = host_sign_in.handoff().handle(
        HandoffInput(case["method"], case["headers"], case["body"], VECTORS["page_origin"]),
        SiteUser("48213") if case["member"] else None,
    )

    assert result.status == case["expect_status"]
    assert result.headers["Cache-Control"] == "no-store"
    assert not any(name.lower().startswith("access-control-") for name in result.headers)
    if result.status == 200:
        ticket = json.loads(result.body)["ticket"]
        claims = opener().open(ticket, VECTORS["game"], VECTORS["pkce"]["verifier"], VECTORS["now"]).claims
        assert claims["sub"] == "48213"


def test_the_sealer_output_opens_with_the_vectors_keys() -> None:
    sealer = HostSignIn.create(VECTORS["site_key"]["env_value"], clock=frozen(VECTORS["now"])).sealer

    ticket = sealer.seal(Member("48213", "catenaccio", "pl", "cat@example.com"), VECTORS["pkce"]["challenge"], VECTORS["game"])
    opened = opener().open(ticket, VECTORS["game"], VECTORS["pkce"]["verifier"], VECTORS["now"])

    expected = VECTORS["open"][0]["expect"]["claims"]
    assert list(opened.claims) == list(expected)
    assert {**opened.claims, "jti": None, "sdk": None} == {**expected, "jti": None, "sdk": None, "iat": VECTORS["now"]}
    assert opened.claims["sdk"].startswith("python/")
    assert ticket.startswith("v1.vec1.")
