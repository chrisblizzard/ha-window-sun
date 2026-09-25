"""Sensors for the Window Sun integration."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
)
from homeassistant.const import DEGREE, EntityCategory, UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import WindowSunConfigEntry, WindowSunCoordinator, WindowSunData
from .entity import WindowSunEntity

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class WindowSunSensorEntityDescription(SensorEntityDescription):
    """Describes a Window Sun sensor."""

    value_fn: Callable[[WindowSunData], datetime | float | None]


SENSORS: tuple[WindowSunSensorEntityDescription, ...] = (
    WindowSunSensorEntityDescription(
        key="next_direct_sun",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda data: data.next_direct_sun,
    ),
    WindowSunSensorEntityDescription(
        key="direct_sun_end",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda data: data.direct_sun_end,
    ),
    WindowSunSensorEntityDescription(
        key="profile_angle",
        native_unit_of_measurement=DEGREE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.profile_angle,
    ),
    WindowSunSensorEntityDescription(
        key="sun_angle_to_window",
        native_unit_of_measurement=DEGREE,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.sun_angle_to_window,
    ),
    WindowSunSensorEntityDescription(
        key="overhang_shaded_height",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.INCHES,
        suggested_display_precision=1,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.overhang_shaded_height,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: WindowSunConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Window Sun sensors."""
    async_add_entities(
        WindowSunSensor(entry.runtime_data, description) for description in SENSORS
    )


class WindowSunSensor(WindowSunEntity, SensorEntity):
    """A value derived from the direct-sun forecast."""

    entity_description: WindowSunSensorEntityDescription

    def __init__(
        self,
        coordinator: WindowSunCoordinator,
        description: WindowSunSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> datetime | float | None:
        """Return the sensor value."""
        return self.entity_description.value_fn(self.coordinator.data)
