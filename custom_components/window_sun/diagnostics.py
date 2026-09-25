"""Diagnostics for the Window Sun integration."""

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import WindowSunConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: WindowSunConfigEntry
) -> dict[str, Any]:
    """Return the window settings and forecast, without the home location."""
    data = entry.runtime_data.data
    return {
        "options": dict(entry.options),
        "direct_sun": data.direct_sun,
        "intervals": [
            {"start": interval.start.isoformat(), "end": interval.end.isoformat()}
            for interval in data.intervals
        ],
    }
