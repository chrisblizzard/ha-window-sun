"""Tests for the Window Sun binary sensor."""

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


@pytest.fixture
def platforms() -> list[Platform]:
    """Load only the binary sensor platform."""
    return [Platform.BINARY_SENSOR]


@pytest.mark.freeze_time(MORNING)
async def test_binary_sensor(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Binary sensor state and registry entry at noon on 2026-09-24."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)
