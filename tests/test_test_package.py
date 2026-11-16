"""Keep the discontinued test package out.

The tests run on pytest-homeassistant. Its README says not to install it
together with the package it replaced, since both supply the same fixtures. A
lockfile that still holds the old package, or a test that still imports it,
would bring it back.

The old names are built rather than written out, so this file doesn't report
itself.
"""

from pathlib import Path
import re
import tomllib
from typing import Any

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
