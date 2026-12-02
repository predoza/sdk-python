from __future__ import annotations

from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.core.management.base import BaseCommand, CommandError, CommandParser

from predoza.cli import run_doctor
from predoza.django import conf
from predoza.host_sign_in import HostSignIn
from predoza.site_key import InvalidSiteKey


class Command(BaseCommand):
    help = "Checks the Predoza auto sign-in setup"

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--origin", help="your pages' origin, e.g. https://www.example.com")
        parser.add_argument(
            "--handoff-url",
            help="your handoff route's full URL, e.g. https://www.example.com/predoza/handoff",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            host_sign_in = HostSignIn.create(conf.site_key(), check_url=conf.check_url())
        except (ImproperlyConfigured, InvalidSiteKey) as error:
            raise CommandError(str(error)) from None
        passed = run_doctor(
            host_sign_in,
            options.get("origin"),
            options.get("handoff_url"),
            "Predoza auto sign-in · predoza.django",
            self.stdout,
        )
        if not passed:
            raise CommandError("A check failed; see above")
