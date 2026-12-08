# Window Sun

A Home Assistant helper that forecasts when direct sun will reach a window's
glass, taking a roof overhang into account. Use it to close a shade just before
the sun gets past the overhang, and optionally to reopen it when the direct sun
ends.

## How it works

For each window you enter the compass direction the glass faces, the glass
height, and where the overhang's lower outer edge is: how far it sticks out from
the glass (depth) and how far it sits above the top of the glass (height). From
the sun's position at your Home Assistant location, the helper works out how
much of the glass the overhang shades. As soon as any glass is lit, that's
direct sun.

The forecast covers today and the next two days. It's recomputed each local
midnight, when you change the window's settings, and when Home Assistant's
location changes. The direct sun entities switch at the computed second rather
than on a polling interval.

## Installation

Requires Home Assistant 2026.11 or later.

**HACS:** HACS → ⋮ → Custom repositories → add
`https://github.com/chrisblizzard/ha-window-sun` as an *Integration*, install
**Window Sun**, and restart Home Assistant.

**Manually:** copy (or bind-mount) `custom_components/window_sun` from this
repository into your Home Assistant `config/custom_components/` directory and
restart Home Assistant.

## Adding a window

Settings → Devices & services → Helpers → Create helper → **Window Sun**.

| Field | Meaning |
|---|---|
| Name | Used for the device and entity names, e.g. "Side window". |
| Window azimuth | Compass direction the glass faces, in degrees from true north, clockwise (west is 270). |
| Glass height | Height of the glass, in inches. |
| Overhang depth | Horizontal distance from the glass to the overhang's lower outer edge (fascia or gutter bottom), in inches. |
| Overhang height above the glass | Vertical distance from the top of the glass up to that edge, in inches. |
| Horizon profile | Optional. Trees or buildings that block low sun, as `azimuth:elevation` points listed clockwise and spanning at most 180°, e.g. `235:6, 245:11, 255:9`. Elevation is interpolated between points and is 0 outside them. |

All of these except the name can be changed later from the helper's
**Configure** button.

### Measuring with shadows instead of a ladder

At a known time, measure how far the sun patch reaches straight into the room
from the bottom of the window. With the sun's azimuth `A` and elevation `e` at
that minute (from `sun.sun` history) and your window azimuth `W`:

- `γ = A − W`, wrapped into −180…180 (so W = 350, A = 10 gives 20), and
  `tan Ω = tan e / cos γ`
- lit glass = reach × `tan Ω`, so the shaded band = glass height − lit glass
- the shaded band = `depth × tan Ω − height`

Two readings at different times (early and mid-afternoon work well) give two
equations to solve for depth and height. To add a horizon point, note the minute
direct sun leaves the glass on a clear evening; the sun's azimuth and elevation
at that minute is the point.

## Entities

For a window named "Side window":

| Entity | Description |
|---|---|
| `binary_sensor.side_window_direct_sun` | On while direct sun reaches the glass. |
| `sensor.side_window_next_direct_sun` | When direct sun next starts. Keeps today's time until that moment, then moves to the next day. |
| `sensor.side_window_direct_sun_end` | When the current (or next) period of direct sun ends. |
| `sensor.side_window_profile_angle` | Diagnostic, disabled by default. Sun angle in the vertical plane square to the glass. |
| `sensor.side_window_sun_angle_to_window` | Diagnostic, disabled by default. Sun azimuth relative to straight out from the glass. |
| `sensor.side_window_overhang_shaded_height` | Diagnostic, disabled by default. How much of the glass, from the top, is in the overhang's shadow right now. |

Enable the diagnostic sensors while comparing the model with a real shadow; they
update every minute.

## Closing a shade: the blueprint

[`blueprints/automation/window_sun/close_before_direct_sun.yaml`](blueprints/automation/window_sun/close_before_direct_sun.yaml)
closes a cover at an offset from **Next direct sun** (10 minutes early by
default; use zero or a negative offset). It closes once per period of direct
sun, so if you open the cover again it stays open. With **Reopen when direct sun
ends** turned on, it opens the cover after an optional delay once direct sun
ends.

To install it, open the file on GitHub, copy its URL, and import it from
Settings → Automations & scenes → Blueprints → Import blueprint. Then create an
automation from it and pick the window's **Next direct sun** sensor, its **Direct
sun** binary sensor, and the cover.

## Known limitations

- Weather is ignored: the shade closes on cloudy days too.
- The window frame's side walls aren't modelled, so closing may be slightly
  early when the sun is at a steep angle to the wall.
- The overhang is assumed to extend well past both sides of the window.
- The close isn't retried. If Home Assistant is down at the close time, or the
  cover misses the command, the cover stays open for that period of direct sun.
- With reopen enabled, the cover opens when direct sun ends even if it was closed
  by hand for another reason.
- Changing a window's settings reloads the helper. If the new settings move the
  close time into the past, the blueprint doesn't close the cover for that
  period of direct sun; close it by hand.

## Troubleshooting

- **Close time looks wrong.** Enable the diagnostic sensors and compare
  **Overhang shaded height** with the real shadow on the glass. A consistent
  difference usually means the overhang height is off; a difference that grows
  through the afternoon usually means the window azimuth is off.
- **Next direct sun is unknown.** No direct sun is forecast in the next three
  days, for example a north-facing window in winter, or a horizon profile that
  blocks everything.
- **Diagnostics.** The helper's device page offers *Download diagnostics* with the
  settings and forecast intervals. It contains no coordinates, but the forecast
  times imply your approximate location, so review it before sharing.

## Removal

Delete the helper from Settings → Devices & services → Helpers, delete any
automations created from the blueprint, then uninstall it in HACS (or remove
`custom_components/window_sun`) and restart Home Assistant.

## Development

```bash
uv sync
uv run pytest --cov=custom_components.window_sun --cov-fail-under=100
uv run ruff check . && uv run ruff format --check . && uv run mypy custom_components/window_sun
```

Tests pin `pytest-homeassistant`, and with it the Home Assistant
version they run against. The example location in the tests is Griffith
Observatory, Los Angeles.

`tests/test_workflows.py` holds the workflows to their safety rules: no default
token scopes, a timeout on every job, actions pinned to a commit SHA and images
to a digest. Dependabot proposes updates to the action pins and to the dev
dependencies in `pyproject.toml`, and its security updates propose fixes for any
package in `uv.lock` with an alert, indirect ones included. The actions
policy allows GitHub's own actions and `astral-sh/setup-uv`, so the hassfest and
HACS images run from local actions in `.github/actions/`, pinned by digest.
Dependabot doesn't update them: to update one, replace its digest with the
current one for the tag in its comment. Keep hassfest's tag at the Home Assistant
version the tests run against.

Dependencies wait a week before they're used. Dependabot's cooldown holds back
the packages it bumps, `exclude-newer = "7 days"` in `pyproject.toml` stops uv
from resolving anything newer, indirect dependencies included, and
`tests/test_lockfile_age.py` fails if `uv.lock` names a file uploaded within the
week. Security fixes wait out the week too. If one ever can't, list every package
the fix needs at a version under a week old, including any it pins, in
`exclude-newer-package` under `[tool.uv]` (for example
`exclude-newer-package = { certifi = "1 hour" }`) and in `ALLOWED_NEWER` in that
test, then run `uv lock --upgrade-package <name>`. Remove both once the versions
are a week old.

## License

[Apache License 2.0](LICENSE)
