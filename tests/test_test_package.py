"""Keep the discontinued test package out.

The tests run on pytest-homeassistant. Its README says not to install it
together with the package it replaced, since both supply the same fixtures. A
lockfile that still holds the old package, or a test that still imports it,
would bring it back.

The old names are built rather than written out, so this file doesn't report
itself.
"""

import json
from pathlib import Path
import re
import tomllib
from typing import Any

from homeassistant.util.yaml import load_yaml_dict
import pytest

ROOT = Path(__file__).resolve().parent.parent
OLD_PACKAGE = "pytest-homeassistant" + "-custom-component"
OLD_MODULE = OLD_PACKAGE.replace("-", "_")
OLD_IMPORT = re.compile(rf"^\s*(from|import)\s+{OLD_MODULE}\b", re.MULTILINE)


def stale_test_package(lock: dict[str, Any], sources: dict[str, str]) -> list[str]:
    """Where the lockfile or a test still names the old package."""
    problems = []
    if any(p.get("name") == OLD_PACKAGE for p in lock.get("package", [])):
        problems.append(f"uv.lock holds {OLD_PACKAGE}")
    problems += [
        f"{path} imports the old test package"
        for path, text in sorted(sources.items())
        if OLD_IMPORT.search(text)
    ]
    return problems


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(part) for part in text.split("."))


def minimums_above_tested(tested: str, minimums: dict[str, str]) -> list[str]:
    """The stated minimum versions newer than the version under test."""
    return [
        f"{path} states {minimum}, above the tested {tested}"
        for path, minimum in minimums.items()
        if _version(minimum) > _version(tested)
    ]


def test_old_test_package_is_gone() -> None:
    """Neither uv.lock nor any test names the old package."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    sources = {
        str(p.relative_to(ROOT)): p.read_text() for p in (ROOT / "tests").rglob("*.py")
    }
    assert stale_test_package(lock, sources) == []


GOOD_LOCK = tomllib.loads('[[package]]\nname = "pytest-homeassistant"\nversion = "1"\n')
GOOD_SOURCE = "from pytest_homeassistant.common import MockConfigEntry\n"


def test_clean_inputs_pass() -> None:
    """The new package, and imports from it, are not reported."""
    assert stale_test_package(GOOD_LOCK, {"tests/test_x.py": GOOD_SOURCE}) == []


BAD = [
    pytest.param(
        tomllib.loads(f'[[package]]\nname = "{OLD_PACKAGE}"\nversion = "1"\n'),
        {"tests/test_x.py": GOOD_SOURCE},
        id="old_package_in_lock",
    ),
    pytest.param(
        GOOD_LOCK,
        {"tests/test_x.py": f"from {OLD_MODULE}.common import MockConfigEntry\n"},
        id="from_import",
    ),
    pytest.param(
        GOOD_LOCK,
        {"tests/test_x.py": f"import pytest\nimport {OLD_MODULE}\n"},
        id="plain_import",
    ),
]


@pytest.mark.parametrize(("lock", "sources"), BAD)
def test_old_package_is_reported(lock: dict[str, Any], sources: dict[str, str]) -> None:
    """The old package in the lock, or imported by a test, is reported."""
    assert stale_test_package(lock, sources)


BLUEPRINT = "blueprints/automation/window_sun/close_before_direct_sun.yaml"


README_MINIMUM = re.compile(r"Requires Home Assistant (\d+\.\d+(?:\.\d+)?) or later\.")


def _stated_minimums() -> dict[str, str]:
    """Each place the project states its minimum Home Assistant version."""
    blueprint = load_yaml_dict(str(ROOT / BLUEPRINT))
    readme = README_MINIMUM.search((ROOT / "README.md").read_text())
    assert readme, "README.md no longer states a minimum Home Assistant version"
    return {
        "hacs.json": json.loads((ROOT / "hacs.json").read_text())["homeassistant"],
        BLUEPRINT: blueprint["blueprint"]["homeassistant"]["min_version"],
        "README.md": readme.group(1),
    }


def test_stated_minimums_are_tested() -> None:
    """No stated minimum Home Assistant version is newer than the one under test."""
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    tested = next(p["version"] for p in lock["package"] if p["name"] == "homeassistant")
    assert minimums_above_tested(tested, _stated_minimums()) == []


def test_stated_minimums_agree() -> None:
    """Every place that states the minimum states the same one.

    The README gives it as year.month, which means the .0 release.
    """
    minimums = _stated_minimums()
    assert len({(*_version(v), 0, 0)[:3] for v in minimums.values()}) == 1, minimums


def test_minimums_at_or_below_tested_pass() -> None:
    """A minimum equal to or older than the tested version is fine.

    2026.9.0 is older than 2026.11.1, though it sorts after it as text.
    """
    minimums = {"a": "2026.11.0", "b": "2026.11.1", "c": "2026.9.0"}
    assert minimums_above_tested("2026.11.1", minimums) == []


@pytest.mark.parametrize(
    ("tested", "minimums"),
    [
        pytest.param("2026.11.0", {"a": "2026.12.0"}, id="next_month"),
        pytest.param("2026.11.0", {"a": "2026.11.1"}, id="next_patch"),
        pytest.param("2026.11.0", {"a": "2027.1.0"}, id="next_year"),
    ],
)
def test_minimum_above_tested_is_reported(
    tested: str, minimums: dict[str, str]
) -> None:
    """A minimum newer than the tested version is reported, compared as numbers."""
    assert minimums_above_tested(tested, minimums) == [
        f"a states {minimums['a']}, above the tested {tested}"
    ]
