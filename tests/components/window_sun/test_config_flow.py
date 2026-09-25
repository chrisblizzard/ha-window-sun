"""Tests for the Window Sun config and options flows."""

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.window_sun.const import (
    CONF_GLASS_HEIGHT,
    CONF_HORIZON,
    CONF_OVERHANG_DEPTH,
    CONF_OVERHANG_HEIGHT,
    CONF_WINDOW_AZIMUTH,
    DOMAIN,
)

from .conftest import SIDE_WINDOW_OPTIONS

WINDOW_FIELDS = {
    CONF_WINDOW_AZIMUTH: 244.0,
    CONF_GLASS_HEIGHT: 41.5,
    CONF_OVERHANG_DEPTH: 22.7,
    CONF_OVERHANG_HEIGHT: 12.0,
}


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    """A valid form creates an entry titled with the window name."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Side window", **WINDOW_FIELDS, CONF_HORIZON: "235:6, 245:11"},
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Side window"
    assert result["data"] == {}
    assert result["options"] == {
        CONF_NAME: "Side window",
        **WINDOW_FIELDS,
        CONF_HORIZON: "235:6, 245:11",
    }


async def test_user_flow_invalid_horizon_recovers(hass: HomeAssistant) -> None:
    """A bad horizon shows an error, and a corrected one succeeds."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Side window", **WINDOW_FIELDS, CONF_HORIZON: "245"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_horizon"}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {CONF_NAME: "Side window", **WINDOW_FIELDS, CONF_HORIZON: ""},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("init_integration")
async def test_options_flow_updates_and_reloads(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """Changing the overhang saves the options and reloads the entry."""
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {**WINDOW_FIELDS, CONF_OVERHANG_HEIGHT: 9.6, CONF_HORIZON: ""},
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert mock_config_entry.options == {
        **SIDE_WINDOW_OPTIONS,
        CONF_OVERHANG_HEIGHT: 9.6,
    }
    assert mock_config_entry.state is ConfigEntryState.LOADED


@pytest.mark.usefixtures("init_integration")
async def test_options_flow_invalid_horizon(
    hass: HomeAssistant, mock_config_entry: MockConfigEntry
) -> None:
    """The options flow rejects a bad horizon too."""
    result = await hass.config_entries.options.async_init(mock_config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**WINDOW_FIELDS, CONF_HORIZON: "235:6, 255:9, 245:11"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_horizon"}
