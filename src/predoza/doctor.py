from __future__ import annotations

import enum
import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime
from typing import Any, Optional, Protocol
from urllib.parse import urlsplit

from predoza._version import __version__
from predoza.host_sign_in import HostSignIn

__all__ = [
    "CheckResult",
    "CheckStatus",
    "Doctor",
    "DoctorReport",
    "HttpResponse",
    "HttpTransport",
    "TransportError",
    "UrllibTransport",
]

_CLOCK_WARNING_SECONDS = 15
_CLOCK_LIMIT_SECONDS = 30
_TIMEOUT_SECONDS = 10


class CheckStatus(enum.Enum):
    OK = "ok"
    WARNING = "warning"
    FAILED = "failed"

    def symbol(self, ascii_only: bool = False) -> str:
        if ascii_only:
            return {"ok": "+", "warning": "!", "failed": "x"}[self.value]
        return {"ok": "✓", "warning": "!", "failed": "✗"}[self.value]


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: CheckStatus
    detail: str


@dataclass(frozen=True)
class DoctorReport:
    results: list[CheckResult]

    @property
    def passed(self) -> bool:
        return all(result.status is not CheckStatus.FAILED for result in self.results)

    def result(self, name: str) -> Optional[CheckResult]:
        return next((result for result in self.results if result.name == name), None)

    def lines(self, ascii_only: bool = False) -> list[str]:
        width = max((len(result.name) for result in self.results), default=0)
        return [
            f" {result.status.symbol(ascii_only)} {result.name.ljust(width)}  {result.detail}"
            for result in self.results
        ]

    def summary(self) -> str:
        def count(status: CheckStatus) -> int:
            return sum(1 for result in self.results if result.status is status)

        return (
            f"{len(self.results)} checks · {count(CheckStatus.OK)} passed · "
            f"{count(CheckStatus.FAILED)} failed · {count(CheckStatus.WARNING)} warnings"
        )

    def render(self, title: str, ascii_only: bool = False) -> str:
        text = "\n".join([title, "", *self.lines(ascii_only), "", self.summary()])
        return text.replace("·", "-").replace("→", "->") if ascii_only else text


@dataclass(frozen=True)
class HttpResponse:
    status: int
    headers: dict[str, str] = field(default_factory=dict)
    body: bytes = b""

    def header(self, name: str) -> Optional[str]:
        return {key.lower(): value for key, value in self.headers.items()}.get(name.lower())


class TransportError(Exception):
    pass


class HttpTransport(Protocol):
    def send(
        self, method: str, url: str, headers: Optional[dict[str, str]] = None, body: bytes = b""
    ) -> HttpResponse: ...


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> None:
        return None


class UrllibTransport:
    """The standard library's HTTP client. Redirects are not followed: a redirect is itself a finding."""

    def __init__(self, timeout: float = _TIMEOUT_SECONDS) -> None:
        self._timeout = timeout
        self._opener = urllib.request.build_opener(_NoRedirects())

    def send(
        self, method: str, url: str, headers: Optional[dict[str, str]] = None, body: bytes = b""
    ) -> HttpResponse:
        request = urllib.request.Request(
            url,
            data=body or None,
            headers={"User-Agent": f"predoza-python/{__version__} doctor", **(headers or {})},
            method=method,
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                return self._response(response.status, response.headers.items(), response.read())
        except urllib.error.HTTPError as error:
            return self._response(error.code, error.headers.items(), error.read())
        except (urllib.error.URLError, OSError, ValueError) as error:
            raise TransportError(f"{url} could not be reached") from error

    @staticmethod
    def _response(status: int, header_items: Any, body: bytes) -> HttpResponse:
        return HttpResponse(status, {name.lower(): value for name, value in header_items}, body)


def _json(body: bytes) -> Any:
    try:
        return json.loads(body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


class Doctor:
    """Checks a site's auto sign-in setup from its own server, before any member plays.

    It checks the site key, Predoza's view of it (a check ticket that signs nobody in), the clock, and
    optionally the page origin and the handoff route.
    """

    def __init__(self, host_sign_in: HostSignIn, transport: Optional[HttpTransport] = None) -> None:
        self._host_sign_in = host_sign_in
        self._transport: HttpTransport = transport or UrllibTransport()

    def run(self, page_origin: Optional[str] = None, handoff_url: Optional[str] = None) -> DoctorReport:
        site_key = self._host_sign_in.site_key
        results = [CheckResult("Site key", CheckStatus.OK, f"{site_key.id} · Predoza key {site_key.predoza_kid}")]
        if page_origin is not None:
            results.append(self._page_origin(page_origin))
        results.extend(self._predoza())
        if handoff_url is not None:
            results.extend(self._handoff_route(handoff_url))
        return DoctorReport(results)

    @staticmethod
    def _page_origin(page_origin: str) -> CheckResult:
        parts = urlsplit(page_origin)
        if parts.scheme != "https" or not parts.netloc or parts.path not in ("", "/"):
            return CheckResult(
                "Page origin",
                CheckStatus.FAILED,
                f"{page_origin} - pages must be https; behind a proxy, set trusted proxies",
            )
        return CheckResult("Page origin", CheckStatus.OK, page_origin)

    def _predoza(self) -> list[CheckResult]:
        body = json.dumps({"ticket": self._host_sign_in.sealer.seal_check()}).encode("utf-8")
        try:
            response = self._transport.send(
                "POST",
                self._host_sign_in.check_url,
                {"Content-Type": "application/json", "Accept": "application/json"},
                body,
            )
        except TransportError as error:
            return [CheckResult("Predoza check", CheckStatus.FAILED, str(error))]
        answer = _json(response.body)
        if isinstance(answer, dict) and answer.get("ok") is True:
            client = answer.get("client")
            check = CheckResult(
                "Predoza check",
                CheckStatus.OK,
                f"ticket opened · client {client if isinstance(client, str) else '?'}",
            )
        elif isinstance(answer, dict) and isinstance(answer.get("reason"), str):
            check = CheckResult("Predoza check", CheckStatus.FAILED, f"refused: {answer['reason']}")
        else:
            check = CheckResult("Predoza check", CheckStatus.FAILED, f"unexpected answer {response.status}")
        results = [check]
        predoza_time = self._http_date(response.header("Date"))
        if predoza_time is not None:
            results.append(self._clock(predoza_time))
        return results

    @staticmethod
    def _http_date(value: Optional[str]) -> Optional[int]:
        if not value:
            return None
        try:
            return int(parsedate_to_datetime(value).timestamp())
        except (TypeError, ValueError, IndexError):
            return None

    def _clock(self, predoza_time: int) -> CheckResult:
        drift = int(self._host_sign_in.clock()) - predoza_time
        if drift == 0:
            detail = "in step with Predoza"
        else:
            detail = f"{abs(drift)} s {'behind' if drift < 0 else 'ahead of'} Predoza"
        if abs(drift) >= _CLOCK_LIMIT_SECONDS:
            return CheckResult(
                "Clock", CheckStatus.FAILED, f"{detail} - tickets are refused at {_CLOCK_LIMIT_SECONDS} s"
            )
        if abs(drift) >= _CLOCK_WARNING_SECONDS:
            return CheckResult("Clock", CheckStatus.WARNING, f"{detail} - fails at {_CLOCK_LIMIT_SECONDS} s")
        return CheckResult("Clock", CheckStatus.OK, detail)

    def _handoff_route(self, handoff_url: str) -> list[CheckResult]:
        parts = urlsplit(handoff_url)
        origin = f"{parts.scheme or 'https'}://{parts.netloc.rpartition('@')[2]}"
        body = json.dumps({"challenge": "A" * 43, "game": "doctor"}).encode("utf-8")
        try:
            guest = self._transport.send(
                "POST",
                handoff_url,
                {
                    "Content-Type": "application/json",
                    "Origin": origin,
                    "X-Predoza-Handoff": "1",
                    "Sec-Fetch-Site": "same-origin",
                },
                body,
            )
            unmarked = self._transport.send(
                "POST", handoff_url, {"Content-Type": "application/json", "Origin": origin}, body
            )
            preflight = self._transport.send(
                "OPTIONS",
                handoff_url,
                {
                    "Origin": "https://doctor.invalid",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type,x-predoza-handoff",
                },
            )
        except TransportError as error:
            return [CheckResult("Handoff route", CheckStatus.FAILED, str(error))]

        if guest.status == 204:
            route = CheckResult("Handoff route", CheckStatus.OK, f"POST {handoff_url} → 204 for a guest")
        elif guest.status == 419 or (guest.status in (400, 403) and _is_csrf_refusal(guest)):
            route = CheckResult(
                "Handoff route",
                CheckStatus.FAILED,
                f"{guest.status}: the route checks a CSRF token; exempt it",
            )
        else:
            route = CheckResult(
                "Handoff route",
                CheckStatus.FAILED,
                f"a guest got {guest.status}, expected 204; is the route behind a login or firewall?",
            )
        if unmarked.status == 403:
            guard = CheckResult("Handoff guard", CheckStatus.OK, "a call without X-Predoza-Handoff → 403")
        else:
            guard = CheckResult(
                "Handoff guard",
                CheckStatus.FAILED,
                f"a call without X-Predoza-Handoff got {unmarked.status}, expected 403",
            )
        if preflight.header("Access-Control-Allow-Origin") is None:
            cors = CheckResult("CORS", CheckStatus.OK, "no CORS headers for another site")
        else:
            cors = CheckResult(
                "CORS",
                CheckStatus.FAILED,
                "another site gets Access-Control-Allow-Origin; exclude the handoff path from CORS",
            )
        return [route, guard, cors]


def _is_csrf_refusal(response: HttpResponse) -> bool:
    return b"csrf" in response.body.lower()
