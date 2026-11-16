"""Hold the GitHub Actions workflows, local actions and Dependabot config to the CI rules.

Each rule takes a workflow's or action's text and returns its problems. The real
files must have none, and each rule is shown failing on a small bad example, so
a rule that holds today can't quietly stop checking.
"""

from collections.abc import Callable
from pathlib import Path
import re
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
ACTIONS = sorted((ROOT / ".github" / "actions").glob("*/action.yml"))
DEPENDABOT = ROOT / ".github" / "dependabot.yml"

# An action pinned to a full commit SHA with its version in a comment, and an
# image pinned by digest with its tag in a comment.
PINNED_ACTION = re.compile(r"^[\w.-]+/[\w./-]+@[0-9a-f]{40} # v\S+$")
PINNED_IMAGE = re.compile(r"^docker://[\w./-]+@sha256:[0-9a-f]{64} # \S+")
USES_LINE = re.compile(r"^\s*(?:-\s+)?uses:\s*(.+?)\s*$")
IMAGE_LINE = re.compile(r"^\s*image:\s*(.+?)\s*$")

Rule = Callable[[str], list[str]]


def _jobs(text: str) -> dict[str, dict[str, Any]]:
    jobs: dict[str, dict[str, Any]] = yaml.safe_load(text).get("jobs") or {}
    return jobs


def _steps(text: str) -> list[tuple[str, dict[str, Any]]]:
    return [
        (name, step)
        for name, job in _jobs(text).items()
        for step in job.get("steps") or []
    ]


def empty_top_permissions(text: str) -> list[str]:
    """The workflow grants nothing by default: `permissions: {}` at the top."""
    if yaml.safe_load(text).get("permissions") != {}:
        return ["top-level permissions is not {}"]
    return []


def job_permissions(text: str) -> list[str]:
    """Every job names its own scopes."""
    return [
        f"job {name} has no permissions"
        for name, job in _jobs(text).items()
        if not isinstance(job.get("permissions"), dict)
    ]


def job_timeouts(text: str) -> list[str]:
    """Every job sets timeout-minutes, so a hung job can't run for six hours.

    A job that calls a reusable workflow can't set one; the called workflow's
    own jobs carry theirs, and this rule checks them in that file.
    """
    return [
        f"job {name} has no timeout-minutes"
        for name, job in _jobs(text).items()
        if "uses" not in job and not isinstance(job.get("timeout-minutes"), int)
    ]


def has_concurrency(text: str) -> list[str]:
    """A new push cancels the run for the old commit."""
    if "concurrency" not in yaml.safe_load(text):
        return ["no concurrency group"]
    return []


def checkout_drops_credentials(text: str) -> list[str]:
    """actions/checkout doesn't leave the token in .git/config."""
    return [
        f"job {name}: checkout keeps credentials"
        for name, step in _steps(text)
        if str(step.get("uses", "")).startswith("actions/checkout@")
        and (step.get("with") or {}).get("persist-credentials") is not False
    ]


def pinned_uses(text: str) -> list[str]:
    """Every action is local or pinned to a commit SHA, and no step is docker://.

    The repository's actions policy blocks docker:// steps, so an image runs
    from a local action instead (see pinned_image). This reads the raw lines,
    since YAML drops the version comment.
    """
    problems = []
    for line in text.splitlines():
        match = USES_LINE.match(line)
        if not match:
            continue
        ref = match.group(1)
        if ref.startswith("./"):
            continue
        if ref.startswith("docker://"):
            problems.append(f"docker step, blocked by the actions policy: {ref}")
        elif not PINNED_ACTION.match(ref):
            problems.append(f"unpinned: {ref}")
    return problems


def pinned_image(text: str) -> list[str]:
    """A Docker action runs a published image pinned by digest, not a tag or a build."""
    runs = yaml.safe_load(text).get("runs") or {}
    if runs.get("using") != "docker":
        return []
    images = [m.group(1) for m in map(IMAGE_LINE.match, text.splitlines()) if m]
    if not images:
        return ["docker action without an image line"]
    return [
        f"image not pinned by digest: {i}" for i in images if not PINNED_IMAGE.match(i)
    ]


def no_expressions_in_run(text: str) -> list[str]:
    """No ${{ }} is pasted into a shell script; values come in through env."""
    return [
        f"job {name}: expression in run"
        for name, step in _steps(text)
        if "${{" in str(step.get("run", ""))
    ]


def artifact_retention(text: str) -> list[str]:
    """Every uploaded artifact sets retention-days."""
    return [
        f"job {name}: artifact without retention-days"
        for name, step in _steps(text)
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
        and "retention-days" not in (step.get("with") or {})
    ]


RULES: list[Rule] = [
    empty_top_permissions,
    job_permissions,
    job_timeouts,
    has_concurrency,
    checkout_drops_credentials,
    pinned_uses,
    no_expressions_in_run,
    artifact_retention,
]

# A local action may be composite, with steps of its own, so it keeps the
# pinning rule as well.
ACTION_RULES: list[Rule] = [pinned_uses, pinned_image]

CHECKOUT = "actions/checkout@" + "0" * 40 + " # v1.0.0"
UPLOAD = "actions/upload-artifact@" + "0" * 40 + " # v1.0.0"
IMAGE = "docker://ghcr.io/example/image@sha256:" + "0" * 64 + " # latest"

# A local Docker action that keeps its rules.
GOOD_ACTION = f"""\
name: example
description: An example
runs:
  using: docker
  image: {IMAGE}
"""

# A workflow that keeps every rule; each bad example below breaks exactly one.
GOOD = f"""\
on: push
permissions: {{}}
concurrency:
  group: ci-${{{{ github.ref }}}}
  cancel-in-progress: true
jobs:
  test:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    permissions:
      contents: read
    steps:
      - uses: {CHECKOUT}
        with:
          persist-credentials: false
      - uses: ./local-action
      - run: echo "$TITLE"
        env:
          TITLE: ${{{{ github.event.head_commit.message }}}}
      - uses: {UPLOAD}
        with:
          path: out
          retention-days: 3
  call:
    permissions:
      contents: read
    uses: ./.github/workflows/other.yml
"""

BAD = [
    pytest.param(
        empty_top_permissions,
        GOOD.replace("permissions: {}", "permissions:\n  contents: read"),
        id="top_permissions_not_empty",
    ),
    pytest.param(
        empty_top_permissions,
        GOOD.replace("permissions: {}\n", ""),
        id="top_permissions_missing",
    ),
    pytest.param(
        job_permissions,
        GOOD.replace("    permissions:\n      contents: read\n", ""),
        id="job_permissions_missing",
    ),
    pytest.param(
        job_timeouts,
        GOOD.replace("    timeout-minutes: 10\n", ""),
        id="timeout_missing",
    ),
    pytest.param(
        has_concurrency,
        GOOD.replace(
            "concurrency:\n  group: ci-${{ github.ref }}\n  cancel-in-progress: true\n",
            "",
        ),
        id="concurrency_missing",
    ),
    pytest.param(
        checkout_drops_credentials,
        GOOD.replace("persist-credentials: false", "persist-credentials: true"),
        id="checkout_persists_credentials",
    ),
    pytest.param(
        checkout_drops_credentials,
        GOOD.replace(
            f"      - uses: {CHECKOUT}\n        with:\n          persist-credentials: false\n",
            f"      - uses: {CHECKOUT}\n",
        ),
        id="checkout_without_with",
    ),
    pytest.param(
        pinned_uses, GOOD.replace(CHECKOUT, "actions/checkout@v7"), id="action_by_tag"
    ),
    pytest.param(
        pinned_uses,
        GOOD.replace(CHECKOUT, "actions/checkout@" + "0" * 40),
        id="action_sha_without_version_comment",
    ),
    pytest.param(
        pinned_uses,
        GOOD.replace("./local-action", IMAGE),
        id="docker_step_even_by_digest",
    ),
    pytest.param(
        no_expressions_in_run,
        GOOD.replace(
            'run: echo "$TITLE"', "run: echo ${{ github.event.head_commit.message }}"
        ),
        id="expression_in_run",
    ),
    pytest.param(
        artifact_retention,
        GOOD.replace("          retention-days: 3\n", ""),
        id="artifact_without_retention",
    ),
]

BAD_ACTIONS = [
    pytest.param(
        pinned_image,
        GOOD_ACTION.replace(IMAGE, "docker://ghcr.io/example/image:latest"),
        id="image_by_tag",
    ),
    pytest.param(
        pinned_image,
        GOOD_ACTION.replace(IMAGE, "docker://ghcr.io/example/image@sha256:" + "0" * 64),
        id="image_digest_without_tag_comment",
    ),
    pytest.param(
        pinned_image, GOOD_ACTION.replace(IMAGE, "Dockerfile"), id="image_built"
    ),
    pytest.param(
        pinned_image,
        GOOD_ACTION.replace(f"  image: {IMAGE}\n", ""),
        id="image_missing",
    ),
    pytest.param(
        pinned_uses,
        GOOD_ACTION.replace(
            f"  using: docker\n  image: {IMAGE}\n",
            "  using: composite\n  steps:\n    - uses: actions/checkout@v7\n",
        ),
        id="composite_step_by_tag",
    ),
]


def test_workflows_found() -> None:
    """The rules have workflows to check."""
    assert WORKFLOWS


@pytest.mark.parametrize("workflow", WORKFLOWS, ids=lambda p: p.name)
@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.__name__)
def test_workflow_keeps_rule(rule: Rule, workflow: Path) -> None:
    """Each real workflow keeps each rule."""
    assert rule(workflow.read_text()) == []


@pytest.mark.parametrize("rule", RULES, ids=lambda r: r.__name__)
def test_good_example_keeps_rule(rule: Rule) -> None:
    """The good example keeps every rule, so each bad one differs by one change."""
    assert rule(GOOD) == []


@pytest.mark.parametrize(("rule", "text"), BAD)
def test_rule_fails_on_bad_example(rule: Rule, text: str) -> None:
    """Each rule reports the one thing its bad example breaks."""
    assert text != GOOD
    assert rule(text)


def test_actions_found() -> None:
    """The action rules have local actions to check."""
    assert ACTIONS


@pytest.mark.parametrize("action", ACTIONS, ids=lambda p: p.parent.name)
@pytest.mark.parametrize("rule", ACTION_RULES, ids=lambda r: r.__name__)
def test_action_keeps_rule(rule: Rule, action: Path) -> None:
    """Each local action keeps each action rule."""
    assert rule(action.read_text()) == []


@pytest.mark.parametrize("rule", ACTION_RULES, ids=lambda r: r.__name__)
def test_good_action_keeps_rule(rule: Rule) -> None:
    """The good action keeps every action rule."""
    assert rule(GOOD_ACTION) == []


@pytest.mark.parametrize(("rule", "text"), BAD_ACTIONS)
def test_action_rule_fails_on_bad_example(rule: Rule, text: str) -> None:
    """Each action rule reports the one thing its bad example breaks."""
    assert text != GOOD_ACTION
    assert rule(text)


def test_dependabot_updates_with_cooldown() -> None:
    """Dependabot keeps the action pins and the lockfile current, after a cooldown."""
    config = yaml.safe_load(DEPENDABOT.read_text())
    updates = {update["package-ecosystem"]: update for update in config["updates"]}
    assert set(updates) >= {"github-actions", "uv"}
    for update in updates.values():
        assert update["cooldown"]["default-days"] >= 7
