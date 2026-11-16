"""Hold the release workflow to the rules for publishing.

Pushing a vX.Y.Z tag runs .github/workflows/release.yml. Each rule takes the
workflow's text and returns its problems; the real workflow must have none, and
each rule is shown failing on the real workflow with one thing changed.
"""

from collections.abc import Callable
import json
from pathlib import Path
import re
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
RELEASE = ROOT / ".github" / "workflows" / "release.yml"
CI = ROOT / ".github" / "workflows" / "ci.yml"
MANIFEST = ROOT / "custom_components" / "window_sun" / "manifest.json"

Rule = Callable[[str], list[str]]


def _load(text: str) -> dict[str, Any]:
    doc: dict[str, Any] = yaml.safe_load(text)
    # YAML 1.1 reads the key `on` as True.
    if True in doc:
        doc["on"] = doc.pop(True)
    return doc


def tag_trigger_only(text: str) -> list[str]:
    """It runs only on a pushed v* tag, never on a branch or by hand."""
    if _load(text).get("on") != {"push": {"tags": ["v*"]}}:
        return ["trigger is not only a pushed v* tag"]
    return []


def never_cancelled(text: str) -> list[str]:
    """A fixed concurrency group that never cancels a release halfway."""
    concurrency = _load(text).get("concurrency") or {}
    if "${{" in str(concurrency.get("group", "${{")):
        return ["concurrency group is missing or not fixed"]
    if concurrency.get("cancel-in-progress") is not False:
        return ["cancel-in-progress is not false"]
    return []


def write_scope_only_to_release(text: str) -> list[str]:
    """Only the release job can write, and it runs no checked-out code or action."""
    problems = []
    for name, job in _load(text)["jobs"].items():
        writes = [k for k, v in (job.get("permissions") or {}).items() if v == "write"]
        if name != "release" and writes:
            problems.append(f"job {name} can write {writes}")
    release = _load(text)["jobs"].get("release", {})
    if release.get("permissions") != {"contents": "write"}:
        problems.append("release job's scope is not contents: write alone")
    if any("uses" in step for step in release.get("steps", [])):
        problems.append("release job uses an action")
    return problems


def release_waits_for_checks(text: str) -> list[str]:
    """The release job needs the check and the full test run."""
    needs = _load(text)["jobs"].get("release", {}).get("needs", [])
    missing = {"check", "test"} - set([needs] if isinstance(needs, str) else needs)
    return [f"release job doesn't need {sorted(missing)}"] if missing else []


def checks_tag_version_and_main(text: str) -> list[str]:
    """The check job compares the tag with manifest.json, and requires main."""
    script = "\n".join(
        str(step.get("run", ""))
        for step in _load(text)["jobs"].get("check", {}).get("steps", [])
    )
    problems = []
    if "manifest.json" not in script or '"v$version" != "$tag"' not in script:
        problems.append("check job doesn't compare the tag with manifest.json")
    if 'merge-base --is-ancestor "$GITHUB_SHA" origin/main' not in script:
        problems.append("check job doesn't require the commit to be on main")
    return problems


def runs_ci_for_tests(text: str) -> list[str]:
    """The test job runs ci.yml, the same checks as every push."""
    job = _load(text)["jobs"].get("test", {})
    if job.get("uses") != "./.github/workflows/ci.yml":
        return ["test job doesn't call ci.yml"]
    return []


RULES: list[Rule] = [
    tag_trigger_only,
    never_cancelled,
    write_scope_only_to_release,
    release_waits_for_checks,
    checks_tag_version_and_main,
    runs_ci_for_tests,
]

TEXT = RELEASE.read_text()

BAD = [
    pytest.param(
        tag_trigger_only,
        TEXT.replace('    tags: ["v*"]', '    tags: ["v*"]\n  workflow_dispatch:'),
        id="also_by_hand",
    ),
    pytest.param(
        tag_trigger_only,
        TEXT.replace('    tags: ["v*"]', "    branches: [main]"),
        id="on_branch",
    ),
    pytest.param(
        never_cancelled,
        TEXT.replace("cancel-in-progress: false", "cancel-in-progress: true"),
        id="cancels",
    ),
    pytest.param(
        never_cancelled,
        TEXT.replace("group: release", "group: release-${{ github.ref }}"),
        id="group_per_ref",
    ),
    pytest.param(
        write_scope_only_to_release,
        TEXT.replace(
            "    timeout-minutes: 5\n    permissions:\n      contents: read",
            "    timeout-minutes: 5\n    permissions:\n      contents: write",
            1,
        ),
        id="check_job_writes",
    ),
    pytest.param(
        write_scope_only_to_release,
        TEXT.replace(
            "      contents: write", "      contents: write\n      packages: write"
        ),
        id="release_job_wider_scope",
    ),
    pytest.param(
        write_scope_only_to_release,
        TEXT.replace(
            "      - name: Publish the release",
            "      - uses: actions/checkout@" + "0" * 40 + " # v1.0.0\n"
            "      - name: Publish the release",
        ),
        id="release_job_checks_out",
    ),
    pytest.param(
        release_waits_for_checks,
        TEXT.replace("needs: [check, test]", "needs: check"),
        id="release_skips_tests",
    ),
    pytest.param(
        checks_tag_version_and_main,
        TEXT.replace('"v$version" != "$tag"', "false"),
        id="no_version_check",
    ),
    pytest.param(
        checks_tag_version_and_main,
        TEXT.replace('git merge-base --is-ancestor "$GITHUB_SHA" origin/main', "true"),
        id="no_main_check",
    ),
    pytest.param(
        runs_ci_for_tests,
        TEXT.replace(
            "uses: ./.github/workflows/ci.yml", "uses: ./.github/workflows/other.yml"
        ),
        id="tests_elsewhere",
    ),
]


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.__name__)
def test_release_keeps_rule(rule: Rule) -> None:
    """The release workflow keeps each rule."""
    assert rule(TEXT) == []


@pytest.mark.parametrize(("rule", "text"), BAD)
def test_rule_fails_on_bad_example(rule: Rule, text: str) -> None:
    """Each rule reports the one thing its changed copy breaks."""
    assert text != TEXT
    assert rule(text)


def test_ci_is_callable_without_cache_on_tags() -> None:
    """ci.yml can be called by the release, and restores no cache for a tag."""
    ci = _load(CI.read_text())
    assert "workflow_call" in ci["on"]
    setup_uv = next(
        step
        for step in ci["jobs"]["test"]["steps"]
        if str(step.get("uses", "")).startswith("astral-sh/setup-uv@")
    )
    assert (
        setup_uv["with"]["enable-cache"]
        == "${{ !startsWith(github.ref, 'refs/tags/') }}"
    )


def test_manifest_version_is_semver() -> None:
    """manifest.json holds an X.Y.Z version for a release tag to match."""
    version = json.loads(MANIFEST.read_text())["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", version)
