"""Tests for the Window Sun sensors."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    snapshot_platform,
)
from syrupy.assertion import SnapshotAssertion

from .test_init import MORNING

DIAGNOSTIC_SENSORS = (
    "sensor.side_window_profile_angle",
    "sensor.side_window_sun_angle_to_window",
    "sensor.side_window_overhang_shaded_height",
)


@pytest.fixture
def platforms() -> list[Platform]:
    """Load only the sensor platform."""
    return [Platform.SENSOR]


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("entity_registry_enabled_by_default")
async def test_sensors(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Sensor states and registry entries at noon on 2026-09-24."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


@pytest.mark.freeze_time(MORNING)
@pytest.mark.usefixtures("init_integration")
@pytest.mark.parametrize("entity_id", DIAGNOSTIC_SENSORS)
async def test_diagnostic_sensors_disabled_by_default(
    entity_registry: er.EntityRegistry, entity_id: str
) -> None:
    """The per-minute calibration sensors start disabled."""
    entry = entity_registry.async_get(entity_id)
    assert entry is not None
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION
