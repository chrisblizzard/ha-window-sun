# Move the tests to pytest-homeassistant: Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the test suite on Home Assistant's own `pytest-homeassistant` instead of the discontinued `pytest-homeassistant-custom-component`, and state Home Assistant 2026.11.0 as the minimum version.

**Architecture:** A dependency swap with no change to the integration's code. The existing 159 tests are the proof that the integration still works; one new guard test keeps the old package out.

**Tech Stack:** Python 3.14, uv (with `exclude-newer = "7 days"`), pytest, syrupy snapshots, Home Assistant 2026.11.

**Spec:** `docs/superpowers/specs/2026-11-16-pytest-homeassistant-migration-design.md`

## Global Constraints

- `requires-python = ">=3.14.2"` stays as it is.
- The 7-day rule holds: `exclude-newer = "7 days"` stays in `[tool.uv]`, `ALLOWED_NEWER` stays empty, and `tests/test_lockfile_age.py` passes.
- `pytest-homeassistant` is pinned with `==` to the newest release past the 7-day rule at the time of the work (2026.11.0 until about 19:10 UTC on 2026-11-16, then 2026.11.1).
- No change to anything under `custom_components/`.
- 100% coverage of `custom_components.window_sun`, and `ruff check`, `ruff format --check` and `mypy custom_components/window_sun` all pass.
- The five deprecation warnings from inside Home Assistant and its libraries are left unfiltered.
- Commits use the repository's configured noreply address; no model names in commits or files.

## Review Focus

1. **The `snapshot` fixture on another machine.** Plugin load order decides which `snapshot` wins, and it differed between machines before. The `snapshot` override in `conftest.py` must stay, and the suite must pass on the GitHub runner, not only locally: the branch's pull request runs CI there, and it must pass before merging.
2. **A local virtual environment with both packages.** A `.venv` built before the swap holds the old package; after `uv sync` it must be gone, or its fixtures overlap the new ones. Task 1 checks this.
3. **Snapshot regeneration deleting entries.** `--snapshot-update` removes snapshots it thinks are unused. The suite must still report 13 snapshots after regeneration, and the diff must hold only the expected lines.
4. **A stated minimum above the tested version.** A typo such as `2026.12.0` would claim a version nothing tests. The existing blueprint tests don't catch it: in a trial on Home Assistant 2026.11.0, they passed with `min_version: "2026.12.0"`. Task 2 adds a test that does.
5. **The guard test flagging itself.** It searches the tests for the old module's name, so it must not contain that name as a literal.

## Test Strategy

- Test harness (infrastructure): integration. The existing 159 tests, unchanged apart from imports and one fixture removal, prove the integration on Home Assistant 2026.11.
- Old package kept out (a rule over files): unit. `tests/test_test_package.py` checks `uv.lock` and the test sources, table-tested with bad examples.
- Stated minimum versions (a rule over files): unit. A test compares both stated minimums with the `homeassistant` version in `uv.lock`, table-tested with bad examples.
- Out of scope: testing on more than one Home Assistant version. Each `pytest-homeassistant` release pins exactly one.

---

### Task 1: Swap the test package

**Files:**
- Create: `tests/test_test_package.py`
- Modify: `pyproject.toml` (the dev dependency; `[tool.pytest.ini_options]`)
- Modify: `uv.lock` (by `uv lock`)
- Modify: `tests/components/window_sun/conftest.py`, `test_binary_sensor.py`, `test_blueprint.py`, `test_config_flow.py`, `test_diagnostics.py`, `test_init.py`, `test_sensor.py` (imports)
- Modify: `tests/components/window_sun/snapshots/test_sensor.ambr`, `test_binary_sensor.ambr` (regenerated)
- Modify: `README.md` (Development section)
- Test (unit): `tests/test_test_package.py`
- Test (integration): the whole suite

**Interfaces:**
- Produces: `stale_test_package(lock: dict[str, Any], sources: dict[str, str]) -> list[str]` in `tests/test_test_package.py`. `sources` maps a test file's path to its text. It returns one problem per hit: `"uv.lock holds pytest-homeassistant-custom-component"`, or `"<path> imports the old test package"`.

- [ ] **Step 1: Write the guard test**

In `tests/test_test_package.py`, build the old names without writing them as literals:

```python
OLD_PACKAGE = "pytest-homeassistant" + "-custom-component"
OLD_MODULE = OLD_PACKAGE.replace("-", "_")
```

Tests:

```python
def test_old_test_package_is_gone() -> None:
    lock = tomllib.loads((ROOT / "uv.lock").read_text())
    sources = {str(p): p.read_text() for p in (ROOT / "tests").rglob("*.py")}
    assert stale_test_package(lock, sources) == []


def test_clean_inputs_pass() -> None:
    assert stale_test_package(GOOD_LOCK, {"tests/test_x.py": GOOD_SOURCE}) == []


@pytest.mark.parametrize(("lock", "sources"), BAD)  # ids below
def test_old_package_is_reported(lock, sources) -> None:
    assert stale_test_package(lock, sources)
```

`GOOD_LOCK` holds one package named `pytest-homeassistant`; `GOOD_SOURCE` is `from pytest_homeassistant.common import MockConfigEntry`. `BAD` has three cases: `old_package_in_lock` (a lock package named `OLD_PACKAGE`), `from_import` (`f"from {OLD_MODULE}.common import MockConfigEntry"`), and `plain_import` (`f"import {OLD_MODULE}"`). Match imports with a regular expression on `^\s*(from|import)\s+<OLD_MODULE>\b`, multiline.

- [ ] **Step 2: Run it and see it fail on the real files**

Run: `uv run pytest -q tests/test_test_package.py`
Expected: `test_old_test_package_is_gone` FAILS, naming `uv.lock` and the six test files plus `conftest.py`; the other cases pass.

- [ ] **Step 3: Swap the dependency and find the version**

In `pyproject.toml`, replace `"pytest-homeassistant-custom-component==0.13.375"` with `"pytest-homeassistant"` (unpinned for now). Under `[tool.pytest.ini_options]`, after `testpaths`, add:

```toml
# Let Home Assistant install its httpx alias before respx is imported.
addopts = "-p no:respx"
```

Run `uv lock`, then read the version uv chose: `grep -A1 '^name = "pytest-homeassistant"$' uv.lock`. Pin it: `"pytest-homeassistant==<that version>"`, and run `uv lock` again.
Expected: the lock holds `homeassistant` at the same version as `pytest-homeassistant`, and `pillow` at `13.0.0` or later.

- [ ] **Step 4: Rename the imports and remove the redundant fixture**

In every file under `tests/` that imports `pytest_homeassistant_custom_component`, import from `pytest_homeassistant` instead (the module paths below it are unchanged). In `conftest.py`, delete the `auto_enable_custom_integrations` fixture. Keep the `snapshot` fixture, and change its docstring's second sentence to name `pytest-homeassistant` instead of the old package.

- [ ] **Step 5: Sync and check the old package is gone from the environment**

Run: `uv sync --locked && uv pip show pytest-homeassistant-custom-component`
Expected: the sync succeeds, and `uv pip show` reports the package is not installed.

- [ ] **Step 6: Regenerate the two snapshot files and check the difference**

Run: `uv run pytest -q --snapshot-update tests/components/window_sun/test_sensor.py tests/components/window_sun/test_binary_sensor.py`
Then: `git diff -U0 -- tests/components/window_sun/snapshots | grep -E '^[-+] ' | sed -E 's/^([-+])\s+/\1 /' | sort | uniq -c`
Expected, and nothing else:

```
6 - 'config_subentry_id': <ANY>,
6 + 'config_subentry_id': None,
6 - 'device_id': <ANY>,
6 + 'device_id': <DeviceEntry identifiers=[('window_sun', '01WINDOWSUNSIDEWINDOW00000')]>,
```

If any other line changed, stop and report it rather than committing it.

- [ ] **Step 7: Update the README**

In `README.md`'s Development section, change "Tests pin `pytest-homeassistant-custom-component`" to "Tests pin `pytest-homeassistant`". The rest of that sentence stays.

- [ ] **Step 8: Run every check**

Run: `uv run ruff check . && uv run ruff format --check . && uv run mypy custom_components/window_sun && uv run pytest -q --cov=custom_components.window_sun --cov-report=term-missing --cov-fail-under=100`
Expected: all pass; pytest reports `13 snapshots passed` and no failures, including `test_old_test_package_is_gone` and `tests/test_lockfile_age.py`.

- [ ] **Step 9: Commit**

```bash
git add pyproject.toml uv.lock README.md tests/
git commit -m "test(window-sun): move the tests to pytest-homeassistant"
```

### Task 2: Raise the stated minimum to Home Assistant 2026.11.0

**Files:**
- Modify: `hacs.json` (`"homeassistant"`)
- Modify: `blueprints/automation/window_sun/close_before_direct_sun.yaml` (`homeassistant.min_version`)
- Modify: `tests/test_test_package.py`
- Test (unit): `tests/test_test_package.py`

**Interfaces:**
- Consumes: Task 1's `tests/test_test_package.py` and its `ROOT`.
- Produces: `minimums_above_tested(tested: str, minimums: dict[str, str]) -> list[str]` in `tests/test_test_package.py`. `minimums` maps a file's path to the minimum it states; it returns `"<path> states <minimum>, above the tested <tested>"` for each minimum newer than `tested`. Versions are `X.Y.Z`, compared as integer tuples.

- [ ] **Step 1: Write the test**

```python
def test_stated_minimums_are_tested() -> None:
    tested = <the version of the package named "homeassistant" in uv.lock>
    minimums = {
        "hacs.json": json.loads(...)["homeassistant"],
        "blueprints/automation/window_sun/close_before_direct_sun.yaml":
            yaml.safe_load(...)["blueprint"]["homeassistant"]["min_version"],
    }
    assert minimums_above_tested(tested, minimums) == []

@pytest.mark.parametrize(("tested", "minimums"), [...])  # ids below
def test_minimum_above_tested_is_reported(tested, minimums) -> None:
    assert minimums_above_tested(tested, minimums)
```

Plus `test_minimums_at_or_below_tested_pass`: `("2026.11.1", {"a": "2026.11.0", "b": "2026.11.1"})` gives `[]`. Bad cases: `next_month` (`"2026.11.0"`, `{"a": "2026.12.0"}`), `next_patch` (`"2026.11.0"`, `{"a": "2026.11.1"}`), and `next_year` (`"2026.11.0"`, `{"a": "2027.1.0"}`), which catches a string comparison.

- [ ] **Step 2: Run it and see the bad cases fail for the right reason**

Run: `uv run pytest -q tests/test_test_package.py`
Expected: FAIL, because `minimums_above_tested` doesn't exist yet.

- [ ] **Step 3: Implement `minimums_above_tested(tested: str, minimums: dict[str, str]) -> list[str]`**

- [ ] **Step 4: Run the tests**

Run: `uv run pytest -q tests/test_test_package.py`
Expected: all pass. The current minimums (2026.9.0 and 2026.6.0) are below the tested version.

- [ ] **Step 5: Set both minimums**

`hacs.json`: `"homeassistant": "2026.11.0"`. Blueprint: `min_version: "2026.11.0"`.

- [ ] **Step 6: Run every check**

Run: `uv run ruff check . && uv run ruff format --check . && uv run pytest -q --cov=custom_components.window_sun --cov-fail-under=100`
Expected: all pass.

- [ ] **Step 7: Commit**

```bash
git add hacs.json blueprints/automation/window_sun/close_before_direct_sun.yaml tests/test_test_package.py
git commit -m "build(window-sun): require Home Assistant 2026.11.0"
```
