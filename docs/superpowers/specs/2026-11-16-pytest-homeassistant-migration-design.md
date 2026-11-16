# Move the tests to pytest-homeassistant

A small change: the short design.

## Why

The tests run on `pytest-homeassistant-custom-component`, which its maintainer
has discontinued. Its last release, 0.13.375, pins Home Assistant 2026.10.4, and
its README says it is now broken. Home Assistant publishes the replacement,
`pytest-homeassistant`, versioned with Home Assistant itself. Moving to it runs
the tests on Home Assistant 2026.11 and keeps them on a maintained package. It
also unblocks the 43 open Pillow alerts: Home Assistant 2026.10.4 pins Pillow
12.3.0, and 2026.11 pins 13.0.0, which has the fixes.

## Goals

- The tests run on `pytest-homeassistant`, pinned to the newest release past the
  7-day rule when the work is done (2026.11.0 now; 2026.11.1 from about 19:10 UTC
  on 2026-11-16).
- Everything that holds today still holds: the 7-day rule, 100% coverage, ruff,
  mypy, and the workflow, release and lockfile tests.
- The minimum Home Assistant version the project states is 2026.11.0, since
  that is the only version the tests cover.

## Non-goals

- No change to the integration's code. A throwaway trial on 2026.11.0 needed none.
- No new release. Releasing is a separate step, by the existing tag process.
- Not keeping the stated minimum in step with every future test-package bump.
  It is raised once, here.

## Anti-goals

- Snapshots regenerated without reading the difference. Each change must be one
  the new package means to make.
- Both packages installed at once. The new package's README says they supply
  overlapping fixtures.

## Approaches

1. **Swap in one change (chosen):** replace the dependency, rename the imports,
   add the pytest setting, regenerate and review the two snapshot files. The new
   package's README gives these steps, and the trial confirmed them.
2. **Move gradually, both packages side by side:** ruled out. The new package
   says not to install both.
3. **Stay on the old package:** ruled out. It is discontinued, says it is broken,
   and is stuck on Home Assistant 2026.10.4 with Pillow's vulnerable version.

## What changes

From the trial in a throwaway clone, where every check passed afterwards:

- `pyproject.toml`: `pytest-homeassistant-custom-component==0.13.375` becomes
  `pytest-homeassistant==<version>`. Add `addopts = "-p no:respx"` under
  `[tool.pytest.ini_options]`, which the new package's README requires.
  `uv.lock` follows.
- Six test files: imports from `pytest_homeassistant_custom_component` become
  `pytest_homeassistant`.
- `tests/components/window_sun/conftest.py`: remove the
  `auto_enable_custom_integrations` fixture, since custom integrations are
  enabled by default now. Keep the `snapshot` override: the new package still
  defines `snapshot` over syrupy's, the setup that made results depend on plugin
  load order before. Update its docstring to name the new package.
- `snapshots/test_sensor.ambr` and `snapshots/test_binary_sensor.ambr`:
  regenerated. In the trial, each of the six entities changed in exactly two
  lines: `config_subentry_id` from `<ANY>` to `None`, and `device_id` from
  `<ANY>` to the device it belongs to. The new package records these exactly.
- `hacs.json`: `"homeassistant"` from `2026.9.0` to `2026.11.0`. (Your decision.)
- The blueprint's `min_version`: from `2026.6.0` to `2026.11.0`. (My call,
  applying your reason: its tests also run only on 2026.11.)
- `README.md`: the Development section names the new package.

## Tests

- No new behaviour, so no new behaviour tests. The existing 159 tests are the
  proof: they must all pass on the new package, unchanged apart from imports and
  the fixture removal.
- One guard test (my call): `uv.lock` holds no
  `pytest-homeassistant-custom-component`, and no test imports it, so the two
  packages can't end up installed together. It is shown failing on a lockfile
  and a test file that still name the old package.
- Out of scope: testing on more than one Home Assistant version. Each
  `pytest-homeassistant` release pins exactly one.

## Left to the builder

- The exact version, by the 7-day rule at the time.
- Where the guard test lives, and its wording.
- The five deprecation warnings the new package shows all come from inside Home
  Assistant and its libraries. Leave them unfiltered.
