"""Direct-sun geometry for a vertical window below a horizontal overhang.

Pure Python with no Home Assistant imports. Lengths only appear as ratios, so any
consistent unit works.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import pairwise
import math

GRAZING_LIMIT_DEG = 89.9
MAX_HORIZON_SPAN_DEG = 180
SCAN_STEP = timedelta(minutes=1)
RESOLUTION = timedelta(seconds=1)

type SunPosition = Callable[[datetime], tuple[float, float]]
"""Return (azimuth, elevation) in degrees for an aware datetime."""


class HorizonParseError(ValueError):
    """Raised when a horizon profile string is invalid."""


@dataclass(frozen=True)
class HorizonPoint:
    """Minimum sun elevation at one compass azimuth."""

    azimuth: float
    elevation: float


@dataclass(frozen=True)
class WindowGeometry:
    """A window, its overhang, and the horizon seen from it."""

    azimuth: float
    glass_height: float
    overhang_depth: float
    overhang_height: float
    horizon: tuple[HorizonPoint, ...] = ()


@dataclass(frozen=True)
class Interval:
    """A period of direct sun on the glass: start inclusive, end exclusive."""

    start: datetime
    end: datetime


def parse_horizon(text: str) -> tuple[HorizonPoint, ...]:
    """Parse "az:el, az:el, ..." listed clockwise; an empty string is a flat horizon."""
    if not text.strip():
        return ()
    points: list[HorizonPoint] = []
    for item in text.split(","):
        parts = item.split(":")
        if len(parts) != 2:
            raise HorizonParseError(f"Expected azimuth:elevation, got {item.strip()!r}")
        try:
            azimuth, elevation = float(parts[0]), float(parts[1])
        except ValueError as err:
            raise HorizonParseError(f"Not a number in {item.strip()!r}") from err
        if not 0 <= azimuth < 360:
            raise HorizonParseError(f"Azimuth {azimuth} is outside 0-359.9")
        if not 0 <= elevation <= 90:
            raise HorizonParseError(f"Elevation {elevation} is outside 0-90")
        points.append(HorizonPoint(azimuth, elevation))
    if len(points) < 2:
        raise HorizonParseError("A horizon profile needs at least two points")
    offsets = [(p.azimuth - points[0].azimuth) % 360 for p in points]
    if any(b <= a for a, b in pairwise(offsets)):
        raise HorizonParseError("Points must be listed clockwise without repeats")
    # A window only sees 90 degrees either side of its normal, so a wider span means
    # the points were typed counter-clockwise and would silently invert the profile.
    if offsets[-1] > MAX_HORIZON_SPAN_DEG:
        raise HorizonParseError(
            f"Points span more than {MAX_HORIZON_SPAN_DEG} degrees clockwise"
        )
    return tuple(points)


def horizon_elevation(horizon: tuple[HorizonPoint, ...], azimuth: float) -> float:
    """Interpolate the horizon clockwise from its first point; 0 outside the span."""
    if not horizon:
        return 0.0
    first = horizon[0]
    offset = (azimuth - first.azimuth) % 360
    prev_offset, prev_elevation = 0.0, first.elevation
    for point in horizon[1:]:
        point_offset = (point.azimuth - first.azimuth) % 360
        if offset <= point_offset:
            fraction = (offset - prev_offset) / (point_offset - prev_offset)
            return prev_elevation + fraction * (point.elevation - prev_elevation)
        prev_offset, prev_elevation = point_offset, point.elevation
    return 0.0


def surface_azimuth(window_azimuth: float, sun_azimuth: float) -> float:
    """Sun azimuth relative to the window normal, in [-180, 180)."""
    return (sun_azimuth - window_azimuth + 180) % 360 - 180


def profile_tangent(gamma: float, elevation: float) -> float | None:
    """tan of the profile angle, or None when the sun isn't in front of the window."""
    if abs(gamma) >= GRAZING_LIMIT_DEG or elevation <= 0:
        return None
    return math.tan(math.radians(elevation)) / math.cos(math.radians(gamma))


def shaded_height(window: WindowGeometry, tan_profile: float) -> float:
    """Height of glass, measured down from its top, in the overhang's shadow."""
    band = window.overhang_depth * tan_profile - window.overhang_height
    return min(max(band, 0.0), window.glass_height)


def direct_sun(
    window: WindowGeometry, sun_azimuth: float, sun_elevation: float
) -> bool:
    """Whether any direct sun reaches the glass."""
    if sun_elevation <= horizon_elevation(window.horizon, sun_azimuth):
        return False
    tan_profile = profile_tangent(
        surface_azimuth(window.azimuth, sun_azimuth), sun_elevation
    )
    if tan_profile is None:
        return False
    return shaded_height(window, tan_profile) < window.glass_height


def sunlit_intervals(
    window: WindowGeometry, sun: SunPosition, start: datetime, end: datetime
) -> list[Interval]:
    """Find direct-sun intervals in [start, end); edges fall on whole seconds."""
    start = start.astimezone(UTC).replace(microsecond=0)
    end = end.astimezone(UTC)

    def lit(when: datetime) -> bool:
        return direct_sun(window, *sun(when))

    intervals: list[Interval] = []
    current = start
    state = lit(current)
    opened = start if state else None
    while current < end:
        step_end = min(current + SCAN_STEP, end)
        step_state = lit(step_end)
        if step_state != state:
            edge = _find_edge(lit, current, step_end, state)
            if step_state:
                opened = edge
            elif opened is not None:
                intervals.append(Interval(opened, edge))
                opened = None
            state = step_state
        current = step_end
    if opened is not None:
        intervals.append(Interval(opened, end))
    return intervals


def _find_edge(
    lit: Callable[[datetime], bool], low: datetime, high: datetime, low_state: bool
) -> datetime:
    """Return the first whole second whose state differs from low_state."""
    while high - low > RESOLUTION:
        middle = low + RESOLUTION * ((high - low) // RESOLUTION // 2)
        if lit(middle) == low_state:
            low = middle
        else:
            high = middle
    return high
