from __future__ import annotations

import argparse
import sys
from typing import Optional, Sequence, TextIO

from predoza._version import __version__
from predoza.doctor import Doctor, DoctorReport, HttpTransport
from predoza.host_sign_in import HostSignIn
from predoza.site_key import InvalidSiteKey


def _can_print(text: str, stream: TextIO) -> bool:
    try:
        text.encode(stream.encoding or "utf-8")
    except (UnicodeEncodeError, LookupError):
        return False
    return True


def print_report(report: DoctorReport, title: str, stream: TextIO) -> None:
    text = report.render(title)
    if not _can_print(text, stream):
        text = report.render(title, ascii_only=True)
    stream.write(text + "\n")


def run_doctor(
    host_sign_in: HostSignIn,
    origin: Optional[str],
    handoff_url: Optional[str],
    title: str,
    stream: TextIO,
    transport: Optional[HttpTransport] = None,
) -> bool:
    report = Doctor(host_sign_in, transport).run(origin, handoff_url)
    print_report(report, title, stream)
    return report.passed


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="predoza", description="Predoza auto sign-in tools")
    parser.add_argument("--version", action="version", version=f"predoza {__version__}")
    commands = parser.add_subparsers(dest="command", metavar="command")
    doctor = commands.add_parser(
        "doctor",
        help="check the auto sign-in setup",
        description="Checks PREDOZA_SITE_KEY with Predoza without signing anyone in.",
    )
    doctor.add_argument("--origin", help="your pages' origin, e.g. https://www.example.com")
    doctor.add_argument(
        "--handoff-url", help="your handoff route's full URL, e.g. https://www.example.com/predoza/handoff"
    )
    return parser


def main(argv: Optional[Sequence[str]] = None, transport: Optional[HttpTransport] = None) -> int:
    parser = _parser()
    arguments = parser.parse_args(argv)
    if arguments.command != "doctor":
        parser.print_help()
        return 0
    try:
        host_sign_in = HostSignIn.from_env()
    except InvalidSiteKey as error:
        sys.stderr.write(f"{error}\n")
        return 1
    passed = run_doctor(
        host_sign_in,
        arguments.origin,
        arguments.handoff_url,
        "Predoza auto sign-in · predoza (Python)",
        sys.stdout,
        transport,
    )
    return 0 if passed else 1
