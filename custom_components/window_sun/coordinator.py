"""Coordinator for the Window Sun integration."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime, timedelta
import logging
import math
from typing import Any

from astral import Observer
import astral.sun
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers.event import async_track_point_in_utc_time
from homeassistant.helpers.sun import get_astral_observer
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .const import (
    CONF_GLASS_HEIGHT,
    CONF_HORIZON,
    CONF_OVERHANG_DEPTH,
    CONF_OVERHANG_HEIGHT,
    CONF_WINDOW_AZIMUTH,
    SEARCH_DAYS,
    UPDATE_INTERVAL,
)
from .geometry import (
    Interval,
    WindowGeometry,
    parse_horizon,
    profile_tangent,
    shaded_height,
    sunlit_intervals,
    surface_azimuth,
)

_LOGGER = logging.getLogger(__name__)

type WindowSunConfigEntry = ConfigEntry[WindowSunCoordinator]


@dataclass(frozen=True)
class WindowSunData:
    """State derived for one refresh."""

    direct_sun: bool
    next_direct_sun: datetime | None
    direct_sun_end: datetime | None
    sun_angle_to_window: float
    profile_angle: float | None
    overhang_shaded_height: float | None
    intervals: tuple[Interval, ...]


def window_from_options(options: Mapping[str, Any]) -> WindowGeometry:
    """Build the window geometry from config entry options."""
    return WindowGeometry(
        azimuth=options[CONF_WINDOW_AZIMUTH],
        glass_height=options[CONF_GLASS_HEIGHT],
        overhang_depth=options[CONF_OVERHANG_DEPTH],
        overhang_height=options[CONF_OVERHANG_HEIGHT],
        horizon=parse_horizon(options.get(CONF_HORIZON, "")),
    )


class WindowSunCoordinator(DataUpdateCoordinator[WindowSunData]):
    """Forecast direct sun on one window and refresh exactly at its edges."""

    config_entry: WindowSunConfigEntry

    def __init__(self, hass: HomeAssistant, entry: WindowSunConfigEntry) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=UPDATE_INTERVAL,
        )
        self.window = window_from_options(entry.options)
        self._intervals: tuple[Interval, ...] = ()
        self._intervals_day: date | None = None
        self._unsub_boundary: CALLBACK_TYPE | None = None

    def invalidate_intervals(self) -> None:
        """Force the next refresh to recompute the forecast."""
        self._intervals_day = None

    async def _async_update_data(self) -> WindowSunData:
        """Derive the current state, recomputing the forecast once per local day."""
        now = dt_util.utcnow()
        observer = get_astral_observer(self.hass)
        today = dt_util.as_local(now).date()
        if self._intervals_day != today:
            self._intervals = await self.hass.async_add_executor_job(
                self._compute_intervals, observer, today
            )
            self._intervals_day = today
        self._schedule_next_boundary(now)
        return self._derive(observer, now)

    def _compute_intervals(
        self, observer: Observer, today: date
    ) -> tuple[Interval, ...]:
        """Search SEARCH_DAYS local days starting today. Runs in the executor."""
        start = dt_util.start_of_local_day(today)
        end = dt_util.start_of_local_day(today + timedelta(days=SEARCH_DAYS))

        def sun(when: datetime) -> tuple[float, float]:
            return astral.sun.azimuth(observer, when), astral.sun.elevation(
                observer, when
            )

        return tuple(sunlit_intervals(self.window, sun, start, end))

    def _derive(self, observer: Observer, now: datetime) -> WindowSunData:
        current = next((i for i in self._intervals if i.start <= now < i.end), None)
        upcoming = next((i for i in self._intervals if i.start > now), None)
        end_source = current or upcoming
        azimuth = astral.sun.azimuth(observer, now)
        elevation = astral.sun.elevation(observer, now)
        gamma = surface_azimuth(self.window.azimuth, azimuth)
        tan_profile = profile_tangent(gamma, elevation)
        return WindowSunData(
            direct_sun=current is not None,
            next_direct_sun=upcoming.start if upcoming else None,
            direct_sun_end=end_source.end if end_source else None,
            sun_angle_to_window=round(gamma, 1),
            profile_angle=(
                None
                if tan_profile is None
                else round(math.degrees(math.atan(tan_profile)), 1)
            ),
            overhang_shaded_height=(
                None
                if tan_profile is None
                else round(shaded_height(self.window, tan_profile), 1)
            ),
            intervals=self._intervals,
        )

    def _schedule_next_boundary(self, now: datetime) -> None:
        self._cancel_boundary()
        boundary = min(
            (edge for i in self._intervals for edge in (i.start, i.end) if edge > now),
            default=None,
        )
        if boundary is not None:
            self._unsub_boundary = async_track_point_in_utc_time(
                self.hass, self._async_boundary_reached, boundary
            )

    async def _async_boundary_reached(self, _now: datetime) -> None:
        self._unsub_boundary = None
        await self.async_refresh()

    def _cancel_boundary(self) -> None:
        if self._unsub_boundary is not None:
            self._unsub_boundary()
            self._unsub_boundary = None

    async def async_shutdown(self) -> None:
        """Cancel the boundary timer along with the refresh interval."""
        self._cancel_boundary()
        await super().async_shutdown()
