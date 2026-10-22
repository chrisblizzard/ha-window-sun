"""End-to-end tests for the "Close cover before direct sun" blueprint."""

from datetime import datetime, timedelta
from pathlib import Path
import shutil

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    async_fire_time_changed,
    async_mock_service,
)

BLUEPRINT = (
    Path(__file__).parents[3]
    / "blueprints/automation/window_sun/close_before_direct_sun.yaml"
)
COVER = "cover.side_window_shade"
MORNING = datetime.fromisoformat("2026-09-24T12:00:00-07:00")
AFTER_EARLY_CLOSE = datetime.fromisoformat("2026-09-24T13:05:00-07:00")
AFTERNOON = datetime.fromisoformat("2026-09-24T16:00:00-07:00")


@pytest.fixture
async def automation(
    hass: HomeAssistant, tmp_path: Path, request: pytest.FixtureRequest
) -> None:
    """Install the blueprint and create an automation from it."""
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints/automation/window_sun" / BLUEPRINT.name
    target.parent.mkdir(parents=True)
    shutil.copy(BLUEPRINT, target)
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "id": "side_window_sun",
                "use_blueprint": {
                    "path": f"window_sun/{BLUEPRINT.name}",
                    "input": {
                        "next_direct_sun": "sensor.side_window_next_direct_sun",
                        "direct_sun": "binary_sensor.side_window_direct_sun",
                        "cover": {"entity_id": COVER},
                        **request.param,
                    },
                },
            }
        },
    )
    await hass.async_block_till_done()


def _timestamp(hass: HomeAssistant, entity_id: str) -> datetime:
    state = hass.states.get(entity_id)
    assert state is not None
    parsed = dt_util.parse_datetime(state.state)
    assert parsed is not None
    return parsed


async def _advance_to(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, when: datetime
) -> None:
    freezer.move_to(when)
    async_fire_time_changed(hass, when)
    await hass.async_block_till_done()


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize("automation", [{}], indirect=True)
async def test_closes_ten_minutes_early(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, automation: None
) -> None:
    """With the defaults the cover closes 10 minutes early, and only then."""
    close_calls: list[ServiceCall] = async_mock_service(hass, "cover", "close_cover")
    start = _timestamp(hass, "sensor.side_window_next_direct_sun")

    await _advance_to(hass, freezer, start - timedelta(minutes=10, seconds=1))
    assert close_calls == []

    await _advance_to(hass, freezer, start - timedelta(minutes=10))
    assert len(close_calls) == 1
    assert close_calls[0].data["entity_id"] == [COVER]

    await _advance_to(hass, freezer, start + timedelta(minutes=5))
    assert len(close_calls) == 1, "a cover opened by hand must stay open"


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize(
    "automation",
    [pytest.param({"close_offset": {"hours": 0, "minutes": 0, "seconds": 0}}, id="0")],
    indirect=True,
)
async def test_zero_offset_closes_at_start(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, automation: None
) -> None:
    """A zero offset closes when direct sun starts, before the sensor moves on."""
    close_calls: list[ServiceCall] = async_mock_service(hass, "cover", "close_cover")
    start = _timestamp(hass, "sensor.side_window_next_direct_sun")

    await _advance_to(hass, freezer, start - timedelta(seconds=1))
    assert close_calls == []

    await _advance_to(hass, freezer, start)
    assert len(close_calls) == 1


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize(
    "automation",
    [pytest.param({"reopen": True, "reopen_delay": {"minutes": 5}}, id="reopen")],
    indirect=True,
)
async def test_reopens_after_delay(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, automation: None
) -> None:
    """With reopen enabled the cover opens the delay after direct sun ends."""
    open_calls: list[ServiceCall] = async_mock_service(hass, "cover", "open_cover")
    async_mock_service(hass, "cover", "close_cover")
    start = _timestamp(hass, "sensor.side_window_next_direct_sun")
    await _advance_to(hass, freezer, start)
    end = _timestamp(hass, "sensor.side_window_direct_sun_end")

    await _advance_to(hass, freezer, end)
    await _advance_to(hass, freezer, end + timedelta(minutes=4))
    assert open_calls == []

    await _advance_to(hass, freezer, end + timedelta(minutes=5))
    assert len(open_calls) == 1


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize("automation", [{}], indirect=True)
async def test_no_reopen_by_default(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, automation: None
) -> None:
    """Reopening is opt-in."""
    open_calls: list[ServiceCall] = async_mock_service(hass, "cover", "open_cover")
    async_mock_service(hass, "cover", "close_cover")
    start = _timestamp(hass, "sensor.side_window_next_direct_sun")
    await _advance_to(hass, freezer, start)
    end = _timestamp(hass, "sensor.side_window_direct_sun_end")

    await _advance_to(hass, freezer, end + timedelta(hours=1))
    assert open_calls == []


@pytest.mark.freeze_time(AFTER_EARLY_CLOSE)
@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize("automation", [{}], indirect=True)
async def test_started_after_early_close_time_does_not_close(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, automation: None
) -> None:
    """If HA starts after the early close time, that close is skipped, not retried."""
    close_calls: list[ServiceCall] = async_mock_service(hass, "cover", "close_cover")
    start = _timestamp(hass, "sensor.side_window_next_direct_sun")
    assert start - AFTER_EARLY_CLOSE < timedelta(minutes=10)

    await _advance_to(hass, freezer, start + timedelta(minutes=5))
    assert close_calls == []


@pytest.mark.freeze_time(AFTERNOON)
@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize("automation", [{}], indirect=True)
async def test_started_while_sunlit_does_not_close(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory, automation: None
) -> None:
    """Starting up mid-afternoon doesn't close a shade someone opened by hand."""
    close_calls: list[ServiceCall] = async_mock_service(hass, "cover", "close_cover")
    await _advance_to(hass, freezer, AFTERNOON + timedelta(minutes=5))
    assert close_calls == []
