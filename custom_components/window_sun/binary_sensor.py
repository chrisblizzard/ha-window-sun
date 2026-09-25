"""Binary sensor for the Window Sun integration."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WindowSunConfigEntry
from .entity import WindowSunEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WindowSunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the direct sun binary sensor."""
    async_add_entities([DirectSunBinarySensor(entry.runtime_data, "direct_sun")])


class DirectSunBinarySensor(WindowSunEntity, BinarySensorEntity):
    """On while direct sun reaches the glass."""

    @property
    def is_on(self) -> bool:
        """Return whether direct sun is on the glass."""
        return self.coordinator.data.direct_sun
