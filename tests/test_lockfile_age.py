"""Hold every package in uv.lock, indirect dependencies included, to a week's age.

pyproject.toml sets uv's exclude-newer to "7 days", so uv won't pick a newer
file, whoever rebuilds the lockfile. This test checks the result: every file the
lockfile names from a registry was uploaded at least a week before the test
runs. It needs no comparison with main, because a file that was old enough when
it was locked only gets older.

Dependabot's cooldown covers only the packages it bumps. This also covers what
uv resolves around them, which is where a new indirect dependency would come in.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
import re
import tomllib
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "uv.lock"
PYPROJECT = ROOT / "pyproject.toml"
MIN_AGE = timedelta(days=7)

# Package and version pairs allowed in younger than MIN_AGE: only for an urgent
# fix, such as a security release, with a matching exclude-newer-package entry
# under [tool.uv] in pyproject.toml. Remove each one once it is a week old;
# test_exceptions_still_needed fails until it is.
ALLOWED_NEWER: set[tuple[str, str]] = set()

FRACTION = re.compile(r"\.(\d+)")


def _parse(stamp: str) -> datetime:
    """Parse an RFC 3339 time, trimming nanoseconds to what datetime holds."""
    stamp = FRACTION.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), stamp, count=1)
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def _files(package: dict[str, Any]) -> list[dict[str, Any]]:
    files = list(package.get("wheels", []))
    if "sdist" in package:
        files.append(package["sdist"])
    return files


def too_young(
    lock: dict[str, Any],
    now: datetime,
    allowed: set[tuple[str, str]] = ALLOWED_NEWER,
) -> list[str]:
    """The lockfile's registry files uploaded less than MIN_AGE before now.

    A registry file with no upload time can't be checked, so it counts as a
    problem too.
    """
    problems = []
    for package in lock.get("package", []):
        if "registry" not in package.get("source", {}):
            continue
        name, version = package["name"], package["version"]
        if (name, version) in allowed:
            continue
        for file in _files(package):
            if "upload-time" not in file:
                problems.append(f"{name} {version}: a file with no upload time")
            elif now - _parse(file["upload-time"]) < MIN_AGE:
                problems.append(f"{name} {version}: uploaded {file['upload-time']}")
    return problems


def _lock(*packages: str) -> dict[str, Any]:
    return tomllib.loads("version = 1\n" + "".join(packages))


NOW = datetime(2026, 6, 15, tzinfo=UTC)
OLD = "2026-06-01T00:00:00.123Z"
YOUNG = "2026-06-12T00:00:00Z"


def _package(name: str, sdist: str | None, *wheels: str | None) -> str:
    def entry(stamp: str | None) -> str:
        time = f', upload-time = "{stamp}"' if stamp else ""
        return f'{{ url = "https://files.example/{name}", hash = "sha256:00"{time} }}'

    text = (
        f'\n[[package]]\nname = "{name}"\nversion = "1.0.0"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
    )
    if sdist is not None:
        text += f"sdist = {entry(sdist)}\n"
    if wheels:
        text += "wheels = [\n" + "".join(f"    {entry(w)},\n" for w in wheels) + "]\n"
    return text


GOOD = _lock(
    _package("old", OLD, OLD, OLD),
    '\n[[package]]\nname = "local"\nversion = "0"\nsource = { virtual = "." }\n',
)

BAD = [
    pytest.param(_lock(_package("young", YOUNG, OLD)), id="young_sdist"),
    pytest.param(
        _lock(_package("young", OLD, OLD, YOUNG)), id="young_wheel_on_old_release"
    ),
    pytest.param(_lock(_package("young", None, YOUNG)), id="wheel_only_release"),
    pytest.param(_lock(_package("unknown", OLD, None)), id="file_without_upload_time"),
]


def test_lockfile_is_a_week_old() -> None:
    """Every registry file in uv.lock was uploaded at least a week ago."""
    lock = tomllib.loads(LOCK.read_text())
    assert too_young(lock, datetime.now(UTC)) == []


def test_good_lock_passes() -> None:
    """Old files pass, and packages from outside a registry are left out."""
    assert too_young(GOOD, NOW) == []


@pytest.mark.parametrize("lock", BAD)
def test_bad_lock_fails(lock: dict[str, Any]) -> None:
    """A young file, or one with no upload time, is reported."""
    assert too_young(lock, NOW)


def test_allowed_newer_passes() -> None:
    """A package and version on the exceptions list is let through."""
    lock = _lock(_package("urgent", YOUNG, YOUNG))
    assert too_young(lock, NOW)
    assert too_young(lock, NOW, {("urgent", "1.0.0")}) == []


def test_exceptions_still_needed() -> None:
    """Each exception names a locked package that is still under a week old."""
    lock = tomllib.loads(LOCK.read_text())
    locked = {(p["name"], p["version"]): p for p in lock.get("package", [])}
    now = datetime.now(UTC)
    for pair in ALLOWED_NEWER:
        assert pair in locked, f"{pair} is not in uv.lock; remove the exception"
        assert too_young({"package": [locked[pair]]}, now, set()), (
            f"{pair} is a week old now; remove the exception"
        )


def test_uv_resolves_week_old_versions() -> None:
    """uv itself is set to skip versions under a week old, and the lock was made so."""
    pyproject = tomllib.loads(PYPROJECT.read_text())
    assert pyproject["tool"]["uv"]["exclude-newer"] == "7 days"
    lock = tomllib.loads(LOCK.read_text())
    assert lock["options"]["exclude-newer-span"] == "P7D"
