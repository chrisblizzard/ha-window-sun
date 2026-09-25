"""Fixtures for Window Sun tests."""

from collections.abc import Generator
from unittest.mock import PropertyMock, patch

from homeassistant.const import CONF_NAME, Platform
from homeassistant.core import HomeAssistant
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.syrupy import HomeAssistantSnapshotExtension
from syrupy.assertion import SnapshotAssertion

from custom_components.window_sun import PLATFORMS
from custom_components.window_sun.const import (
    CONF_GLASS_HEIGHT,
    CONF_HORIZON,
    CONF_OVERHANG_DEPTH,
    CONF_OVERHANG_HEIGHT,
    CONF_WINDOW_AZIMUTH,
    DOMAIN,
)

SIDE_WINDOW_OPTIONS = {
    CONF_NAME: "Side window",
    CONF_WINDOW_AZIMUTH: 244.0,
    CONF_GLASS_HEIGHT: 41.5,
    CONF_OVERHANG_DEPTH: 22.7,
    CONF_OVERHANG_HEIGHT: 12.0,
    CONF_HORIZON: "",
}


@pytest.fixture
def snapshot(snapshot: SnapshotAssertion) -> SnapshotAssertion:
    """Use the Home Assistant snapshot format whichever plugin registered first.

    Both syrupy and pytest-homeassistant-custom-component define `snapshot`; which
    one wins depends on plugin load order, which differs between machines.
    """
    return snapshot.use_extension(HomeAssistantSnapshotExtension)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Let Home Assistant load integrations from custom_components."""


@pytest.fixture(autouse=True)
async def observatory_location(hass: HomeAssistant) -> None:
    """Put Home Assistant at Griffith Observatory, Los Angeles."""
    await hass.config.async_update(
        latitude=34.11843,
        longitude=-118.30041,
        elevation=0,
        time_zone="America/Los_Angeles",
        unit_system="us_customary",
    )


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """Return the side window entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Side window",
        options=SIDE_WINDOW_OPTIONS,
        entry_id="01WINDOWSUNSIDEWINDOW00000",
    )


@pytest.fixture
def entity_registry_enabled_by_default() -> Generator[None]:
    """Enable entities that are disabled by default."""
    with patch(
        "homeassistant.helpers.entity.Entity.entity_registry_enabled_default",
        return_value=True,
        new_callable=PropertyMock,
    ):
        yield


@pytest.fixture
def platforms() -> list[Platform]:
    """Platforms to load: all of them unless a test module overrides this."""
    return PLATFORMS


@pytest.fixture
async def init_integration(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry, platforms: list[Platform]
) -> MockConfigEntry:
    """Set up the side window entry with only the requested platforms."""
    mock_config_entry.add_to_hass(hass)
    with patch("custom_components.window_sun.PLATFORMS", platforms):
        assert await hass.config_entries.async_setup(mock_config_entry.entry_id)
        await hass.async_block_till_done()
    return mock_config_entry
