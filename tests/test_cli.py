from __future__ import annotations

import json
import subprocess
import sys
import time
from typing import Any

import pytest

from predoza.cli import main
from predoza.doctor import HttpResponse
from predoza.testing import TestKeys

from .support import FakeTransport


def predoza(keys: TestKeys) -> FakeTransport:
    def answer(method: str, url: str, headers: dict[str, str], body: bytes) -> HttpResponse:
        site_key = keys.opener().check(json.loads(body)["ticket"], int(time.time())).site_key_id
        return HttpResponse(200, {}, json.dumps({"ok": True, "client": "example", "site_key": site_key}).encode())

    return FakeTransport(answer)


def test_the_doctor_passes_with_a_working_key(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    keys = TestKeys.create()
    monkeypatch.setenv("PREDOZA_SITE_KEY", keys.env_value)

    code = main(["doctor", "--origin", "https://www.example.com"], transport=predoza(keys))

    out = capsys.readouterr().out
    assert code == 0
    assert out.startswith("Predoza auto sign-in · predoza (Python)\n\n")
    assert "3 checks · 3 passed · 0 failed · 0 warnings" in out
    assert keys.env_value.split(".")[3] not in out


def test_the_doctor_fails_on_a_failed_check(monkeypatch: pytest.MonkeyPatch, capsys: Any) -> None:
    monkeypatch.setenv("PREDOZA_SITE_KEY", TestKeys.create().env_value)
    refusing = FakeTransport(lambda *args: HttpResponse(422, {}, b'{"ok":false,"reason":"unknown_site_key"}'))

    assert main(["doctor"], transport=refusing) == 1
    assert "refused: unknown_site_key" in capsys.readouterr().out


@pytest.mark.parametrize("value", [None, "", "pzsk.broken"])
def test_a_missing_or_damaged_key_is_explained(monkeypatch: pytest.MonkeyPatch, capsys: Any, value: Any) -> None:
    if value is None:
        monkeypatch.delenv("PREDOZA_SITE_KEY", raising=False)
    else:
        monkeypatch.setenv("PREDOZA_SITE_KEY", value)

    assert main(["doctor"]) == 1
    assert "PREDOZA_SITE_KEY" in capsys.readouterr().err


def test_the_console_script_runs_as_a_module() -> None:
    result = subprocess.run([sys.executable, "-m", "predoza", "--version"], capture_output=True, text=True, check=True)

    assert result.stdout.strip() == "predoza 1.0.0"


def test_without_a_command_it_shows_help(capsys: Any) -> None:
    assert main([]) == 0
    assert "doctor" in capsys.readouterr().out
