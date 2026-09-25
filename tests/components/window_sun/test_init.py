"""Tests for Window Sun setup, scheduling and unload."""

from datetime import datetime, timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.window_sun.const import (
    CONF_OVERHANG_DEPTH,
    CONF_OVERHANG_HEIGHT,
    CONF_WINDOW_AZIMUTH,
)

from .conftest import SIDE_WINDOW_OPTIONS

DIRECT_SUN = "binary_sensor.side_window_direct_sun"
NEXT_DIRECT_SUN = "sensor.side_window_next_direct_sun"
DIRECT_SUN_END = "sensor.side_window_direct_sun_end"
MORNING = datetime.fromisoformat("2026-09-24T12:00:00-07:00")
AFTERNOON = datetime.fromisoformat("2026-09-24T16:00:00-07:00")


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
async def test_forecast_before_direct_sun(hass: HomeAssistant) -> None:
    """Before the sun clears the overhang, the next start is today at ~13:10."""
    assert hass.states.get(DIRECT_SUN).state == STATE_OFF
    start = dt_util.as_local(_timestamp(hass, NEXT_DIRECT_SUN))
    assert start.date() == MORNING.date()
    assert (start.hour, start.minute) in {(13, 9), (13, 10), (13, 11)}
    assert _timestamp(hass, DIRECT_SUN_END) > start


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("init_integration")
async def test_states_change_exactly_at_edges(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """The binary sensor flips at the start and end, and the timestamps roll on."""
    start = _timestamp(hass, NEXT_DIRECT_SUN)
    end = _timestamp(hass, DIRECT_SUN_END)

    await _advance_to(hass, freezer, start - timedelta(seconds=1))
    assert hass.states.get(DIRECT_SUN).state == STATE_OFF

    await _advance_to(hass, freezer, start)
    assert hass.states.get(DIRECT_SUN).state == STATE_ON
    assert _timestamp(hass, NEXT_DIRECT_SUN) - start > timedelta(hours=23)
    assert _timestamp(hass, DIRECT_SUN_END) == end

    await _advance_to(hass, freezer, end)
    assert hass.states.get(DIRECT_SUN).state == STATE_OFF
    assert _timestamp(hass, DIRECT_SUN_END) - end > timedelta(hours=23)


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("init_integration")
async def test_midnight_recomputes_forecast(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """After local midnight the forecast still points at the new day's start."""
    tomorrow_noon = MORNING + timedelta(days=1)
    await _advance_to(
        hass, freezer, MORNING.replace(hour=23, minute=59) + timedelta(minutes=2)
    )
    await _advance_to(hass, freezer, tomorrow_noon)
    assert (
        dt_util.as_local(_timestamp(hass, NEXT_DIRECT_SUN)).date()
        == tomorrow_noon.date()
    )


@pytest.mark.freeze_time(MORNING)
async def test_options_change_moves_start(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Lowering the overhang edge delays direct sun."""
    before = _timestamp(hass, NEXT_DIRECT_SUN)

    hass.config_entries.async_update_entry(
        init_integration, options={**SIDE_WINDOW_OPTIONS, CONF_OVERHANG_HEIGHT: 6.0}
    )
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert _timestamp(hass, NEXT_DIRECT_SUN) > before


@pytest.mark.freeze_time(MORNING)
async def test_location_change_recomputes(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Moving Home Assistant changes the forecast without a reload."""
    before = _timestamp(hass, NEXT_DIRECT_SUN)

    await hass.config.async_update(longitude=-100.0)
    await hass.async_block_till_done()

    assert _timestamp(hass, NEXT_DIRECT_SUN) != before


@pytest.mark.freeze_time(MORNING)
async def test_unload(hass: HomeAssistant, init_integration: MockConfigEntry) -> None:
    """Unloading cancels every timer; the harness fails on lingering ones."""
    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()
    assert init_integration.state is ConfigEntryState.NOT_LOADED


@pytest.mark.freeze_time(MORNING)
async def test_window_that_never_gets_sun(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """A north-facing window in autumn has no forecast and stays shaded."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, options={**SIDE_WINDOW_OPTIONS, CONF_WINDOW_AZIMUTH: 0.0}
    )
    assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(DIRECT_SUN).state == STATE_OFF
    assert hass.states.get(NEXT_DIRECT_SUN).state == STATE_UNKNOWN
    assert hass.states.get(DIRECT_SUN_END).state == STATE_UNKNOWN


@pytest.mark.freeze_time(AFTERNOON)
@pytest.mark.usefixtures("init_integration")
async def test_setup_while_sunlit(hass: HomeAssistant) -> None:
    """Starting up during direct sun reports it immediately."""
    assert hass.states.get(DIRECT_SUN).state == STATE_ON
    assert _timestamp(hass, DIRECT_SUN_END).date() == AFTERNOON.date() + timedelta(
        days=1
    )


@pytest.mark.freeze_time(AFTERNOON)
async def test_options_change_while_sunlit(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """A deeper overhang applied mid-afternoon ends direct sun right away."""
    hass.config_entries.async_update_entry(
        init_integration, options={**SIDE_WINDOW_OPTIONS, CONF_OVERHANG_DEPTH: 200.0}
    )
    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(DIRECT_SUN).state == STATE_OFF
