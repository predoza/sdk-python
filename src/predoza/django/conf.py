from __future__ import annotations

import os
from typing import Any, Callable, Optional

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.signals import setting_changed
from django.dispatch import receiver
from django.http import HttpRequest
from django.utils.module_loading import import_string

from predoza.embed import SCRIPT_URL
from predoza.host_sign_in import CHECK_URL, ENV_VARIABLE, HostSignIn
from predoza.member import MemberLookup

RefusalRule = Callable[[HttpRequest], bool]

_cache: dict[str, Any] = {}


def option(name: str, default: Any = None) -> Any:
    return getattr(settings, "PREDOZA", {}).get(name, default)


def site_key() -> str:
    value = option("SITE_KEY") or os.environ.get(ENV_VARIABLE, "")
    if not isinstance(value, str) or not value.strip():
        raise ImproperlyConfigured(
            "Set PREDOZA_SITE_KEY: create a site key on the Auto sign-in page of the Predoza client panel"
        )
    return value


def check_url() -> str:
    return str(option("CHECK_URL", CHECK_URL))


def script_url() -> str:
    return str(option("SCRIPT_URL", SCRIPT_URL))


def login_url() -> Optional[str]:
    value = option("LOGIN_URL", getattr(settings, "LOGIN_URL", None))
    return str(value) if value else None


def register_url() -> Optional[str]:
    value = option("REGISTER_URL")
    return str(value) if value else None


def _load(value: Any) -> Any:
    return import_string(value) if isinstance(value, str) else value


def _members() -> MemberLookup:
    members = _load(option("MEMBERS"))
    if members is None:
        raise ImproperlyConfigured(
            'Set PREDOZA["MEMBERS"] to your MemberDirectory class or function, e.g. "myapp.predoza.Members"'
        )
    return members() if isinstance(members, type) else members


def host_sign_in() -> HostSignIn:
    if "host_sign_in" not in _cache:
        _cache["host_sign_in"] = HostSignIn.create(site_key(), _members(), check_url=check_url())
    return _cache["host_sign_in"]


def refusal_rules() -> list[RefusalRule]:
    if "refusal_rules" not in _cache:
        _cache["refusal_rules"] = [_load(rule) for rule in option("REFUSE_WHEN", ())]
    return _cache["refusal_rules"]


@receiver(setting_changed)
def _forget(setting: str, **kwargs: Any) -> None:
    if setting in ("PREDOZA", "LOGIN_URL"):
        _cache.clear()
