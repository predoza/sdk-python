from __future__ import annotations

import copy
import pickle

import pytest

from predoza import InvalidSiteKey, SiteKey
from predoza.testing import TestKeys


def damaged_values() -> list[tuple[str, str]]:
    parts = TestKeys.create().env_value.split(".")
    return [
        ("empty", ""),
        ("a v1 secret", "a" * 64),
        ("wrong prefix", ".".join(["pzpk", *parts[1:]])),
        ("seed cut short", ".".join([*parts[:3], parts[3][:20]])),
        ("Predoza key cut short", ".".join([parts[0], parts[1], parts[2][:20], parts[3]])),
        ("a padded seed", ".".join([*parts[:3], parts[3] + "="])),
        ("an upper-case Predoza kid", ".".join([parts[0], "TEST", *parts[2:]])),
    ]


@pytest.mark.parametrize("value", [value for _, value in damaged_values()], ids=[name for name, _ in damaged_values()])
def test_a_damaged_value_is_refused_with_a_hint(value: str) -> None:
    with pytest.raises(InvalidSiteKey, match="Auto sign-in page"):
        SiteKey(value)


def test_surrounding_whitespace_is_ignored() -> None:
    env_value = TestKeys.create().env_value

    assert SiteKey(f"  {env_value}\n").id == SiteKey(env_value).id


def test_the_private_half_never_prints_or_leaves() -> None:
    env_value = TestKeys.create().env_value
    seed = env_value.split(".")[3]
    site_key = SiteKey(env_value)

    assert seed not in repr(site_key)
    assert seed not in str(site_key)
    with pytest.raises(TypeError):
        pickle.dumps(site_key)
    with pytest.raises(TypeError):
        copy.deepcopy(site_key)
    with pytest.raises(AttributeError):
        site_key.id = "other"  # type: ignore[misc]
