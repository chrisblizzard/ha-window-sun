"""Tests for the pure geometry module."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from astral import Observer
import astral.sun
import pytest

from custom_components.window_sun.geometry import (
    HorizonParseError,
    HorizonPoint,
    Interval,
    WindowGeometry,
    direct_sun,
    horizon_elevation,
    parse_horizon,
    profile_tangent,
    shaded_height,
    sunlit_intervals,
    surface_azimuth,
)

LOCAL_TZ = ZoneInfo("America/Los_Angeles")
# Griffith Observatory, Los Angeles.
OBSERVATORY = Observer(34.11843, -118.30041, 0)
SIDE_WINDOW = WindowGeometry(
    azimuth=244.0, glass_height=41.5, overhang_depth=22.7, overhang_height=12.0
)


def observatory_sun(when: datetime) -> tuple[float, float]:
    """Real sun position at the observatory."""
    return astral.sun.azimuth(OBSERVATORY, when), astral.sun.elevation(
        OBSERVATORY, when
    )


@pytest.mark.parametrize(
    ("window_azimuth", "sun_azimuth", "expected"),
    [
        pytest.param(244.0, 200.0, -44.0, id="south_of_normal"),
        pytest.param(244.0, 250.0, 6.0, id="right_of_normal"),
        pytest.param(10.0, 350.0, -20.0, id="wrap_through_north_left"),
        pytest.param(350.0, 10.0, 20.0, id="wrap_through_north_right"),
    ],
)
def test_surface_azimuth(
    window_azimuth: float, sun_azimuth: float, expected: float
) -> None:
    """Gamma is the signed angle from the window normal."""
    assert surface_azimuth(window_azimuth, sun_azimuth) == pytest.approx(expected)


def test_worked_example() -> None:
    """Sun 44 degrees off the normal at 50 degrees shades the top 25.7 in."""
    window = WindowGeometry(244.0, 41.5, 15.5, 0.0)
    tan_profile = profile_tangent(surface_azimuth(244.0, 200.0), 50.0)
    assert tan_profile == pytest.approx(1.657, abs=0.005)
    assert shaded_height(window, tan_profile) == pytest.approx(25.7, abs=0.1)
    assert direct_sun(window, 200.0, 50.0)


@pytest.mark.parametrize(
    ("gamma", "elevation"),
    [
        pytest.param(89.9, 30.0, id="grazing"),
        pytest.param(-120.0, 30.0, id="behind_wall"),
        pytest.param(0.0, 0.0, id="on_horizon"),
        pytest.param(0.0, -5.0, id="below_horizon"),
    ],
)
def test_profile_tangent_none_when_sun_not_in_front(
    gamma: float, elevation: float
) -> None:
    """No profile angle unless the sun is above the horizon in front of the glass."""
    assert profile_tangent(gamma, elevation) is None


@pytest.mark.parametrize(
    ("tan_profile", "expected"),
    [
        pytest.param(0.3, 0.0, id="overhang_too_high_to_shade"),
        pytest.param(1.0, 10.7, id="partial"),
        pytest.param(5.0, 41.5, id="fully_shaded_clamped"),
    ],
)
def test_shaded_height(tan_profile: float, expected: float) -> None:
    """The shaded band is D*tan - H clamped to [0, glass height]."""
    assert shaded_height(SIDE_WINDOW, tan_profile) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("sun_azimuth", "sun_elevation", "expected"),
    [
        pytest.param(244.0, 30.0, True, id="square_on_low_sun"),
        pytest.param(180.0, 52.0, False, id="midday_fully_shaded"),
        pytest.param(40.0, 30.0, False, id="behind_wall"),
        pytest.param(244.0, -1.0, False, id="below_horizon"),
    ],
)
def test_direct_sun(sun_azimuth: float, sun_elevation: float, expected: bool) -> None:
    """Direct sun needs the sun in front, above the horizon, below the overhang."""
    assert direct_sun(SIDE_WINDOW, sun_azimuth, sun_elevation) is expected


def test_direct_sun_blocked_by_horizon_profile() -> None:
    """A horizon point above the sun blocks it."""
    window = WindowGeometry(
        244.0, 41.5, 22.7, 12.0, horizon=parse_horizon("235:6, 255:10")
    )
    assert not direct_sun(window, 245.0, 7.0)
    assert direct_sun(window, 245.0, 9.0)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        pytest.param("", (), id="empty"),
        pytest.param("  ", (), id="blank"),
        pytest.param(
            "235:6, 245:11",
            (HorizonPoint(235.0, 6.0), HorizonPoint(245.0, 11.0)),
            id="two_points",
        ),
        pytest.param(
            "350:5,10:5",
            (HorizonPoint(350.0, 5.0), HorizonPoint(10.0, 5.0)),
            id="wraps_north",
        ),
    ],
)
def test_parse_horizon(text: str, expected: tuple[HorizonPoint, ...]) -> None:
    """Valid profiles parse in the order given."""
    assert parse_horizon(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("245", id="missing_colon"),
        pytest.param("245:x, 250:3", id="not_a_number"),
        pytest.param("360:5, 10:5", id="azimuth_out_of_range"),
        pytest.param("245:91, 250:3", id="elevation_out_of_range"),
        pytest.param("245:5", id="single_point"),
        pytest.param("235:6, 255:9, 245:11", id="not_clockwise"),
        pytest.param("255:9, 235:6", id="two_points_counter_clockwise"),
        pytest.param("100:5, 290:5", id="wider_than_a_window_can_see"),
        pytest.param("245:5, 245:6", id="duplicate"),
        pytest.param("235:6, 245:11,", id="trailing_comma"),
    ],
)
def test_parse_horizon_rejects(text: str) -> None:
    """Malformed profiles raise HorizonParseError."""
    with pytest.raises(HorizonParseError):
        parse_horizon(text)


@pytest.mark.parametrize(
    ("azimuth", "expected"),
    [
        pytest.param(235.0, 6.0, id="first_point"),
        pytest.param(240.0, 8.5, id="interpolated"),
        pytest.param(255.0, 9.0, id="last_point"),
        pytest.param(230.0, 0.0, id="before_span"),
        pytest.param(260.0, 0.0, id="after_span"),
    ],
)
def test_horizon_elevation(azimuth: float, expected: float) -> None:
    """Elevation is interpolated inside the span and zero outside it."""
    horizon = parse_horizon("235:6, 245:11, 255:9")
    assert horizon_elevation(horizon, azimuth) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("azimuth", "expected"),
    [
        pytest.param(0.0, 7.5, id="at_north"),
        pytest.param(355.0, 6.25, id="before_north"),
        pytest.param(180.0, 0.0, id="outside"),
    ],
)
def test_horizon_elevation_wraps_north(azimuth: float, expected: float) -> None:
    """A span from 350 to 10 passes through north."""
    horizon = parse_horizon("350:5, 10:10")
    assert horizon_elevation(horizon, azimuth) == pytest.approx(expected)


def test_sunlit_intervals_synthetic() -> None:
    """Edges are found to within a second on a sun path with known crossings."""
    window = WindowGeometry(180.0, 10.0, 10.0, 0.0)
    origin = datetime(2026, 1, 1, tzinfo=UTC)

    # Elevation falls 1 degree per minute from 60; tan(e) < 1 (e < 45) lights the
    # glass. The sun drops below the horizon at minute 60.
    def sun(when: datetime) -> tuple[float, float]:
        return 180.0, 60.0 - (when - origin).total_seconds() / 60

    intervals = sunlit_intervals(window, sun, origin, origin + timedelta(hours=2))
    assert len(intervals) == 1
    assert abs(intervals[0].start - (origin + timedelta(minutes=15))) <= timedelta(
        seconds=1
    )
    assert abs(intervals[0].end - (origin + timedelta(minutes=60))) <= timedelta(
        seconds=1
    )


def test_sunlit_intervals_open_at_end() -> None:
    """An interval still open at the end of the scan is closed at the end."""
    window = WindowGeometry(180.0, 10.0, 0.0, 0.0)
    origin = datetime(2026, 1, 1, tzinfo=UTC)
    end = origin + timedelta(minutes=5)
    assert sunlit_intervals(window, lambda _: (180.0, 30.0), origin, end) == [
        Interval(origin, end)
    ]


@pytest.mark.parametrize(
    ("day", "expected_local_start"),
    [
        pytest.param(date(2026, 12, 21), "11:11", id="winter_solstice"),
        pytest.param(date(2026, 6, 21), "14:29", id="summer_solstice"),
        pytest.param(date(2026, 9, 24), "13:10", id="equinox_week"),
    ],
)
def test_real_sun_start_times(day: date, expected_local_start: str) -> None:
    """Start times match an independent calculation to within a minute."""
    start = datetime(day.year, day.month, day.day, tzinfo=LOCAL_TZ)
    intervals = sunlit_intervals(
        SIDE_WINDOW, observatory_sun, start, start + timedelta(days=1)
    )
    hour, minute = map(int, expected_local_start.split(":"))
    expected = datetime(day.year, day.month, day.day, hour, minute, tzinfo=LOCAL_TZ)
    assert len(intervals) == 1
    assert abs(intervals[0].start - expected) <= timedelta(minutes=1)


@pytest.mark.parametrize(
    "day",
    [
        pytest.param(date(2026, 3, 8), id="spring_forward"),
        pytest.param(date(2026, 11, 1), id="fall_back"),
    ],
)
def test_real_sun_dst_days(day: date) -> None:
    """DST days produce aware, ordered intervals inside the local day."""
    start = datetime(day.year, day.month, day.day, tzinfo=LOCAL_TZ)
    end = start + timedelta(days=1)
    intervals = sunlit_intervals(SIDE_WINDOW, observatory_sun, start, end)
    assert len(intervals) == 1
    assert start <= intervals[0].start < intervals[0].end <= end
    assert intervals[0].start.tzinfo is UTC


def test_horizon_profile_moves_end_earlier() -> None:
    """Obstructions in the west-southwest end direct sun before sunset."""
    start = datetime(2026, 9, 24, tzinfo=LOCAL_TZ)
    end = start + timedelta(days=1)
    blocked = WindowGeometry(
        244.0, 41.5, 22.7, 12.0, horizon=parse_horizon("250:0, 262:12, 275:0")
    )
    open_sky = sunlit_intervals(SIDE_WINDOW, observatory_sun, start, end)
    with_horizon = sunlit_intervals(blocked, observatory_sun, start, end)
    assert with_horizon[0].end < open_sky[0].end - timedelta(minutes=20)


def test_sunlit_interval_edges_are_whole_seconds() -> None:
    """Edges land on whole seconds so timestamp sensor states match them exactly."""
    start = datetime(2026, 9, 24, tzinfo=LOCAL_TZ)
    intervals = sunlit_intervals(
        SIDE_WINDOW, observatory_sun, start, start + timedelta(days=1)
    )
    assert intervals[0].start.microsecond == 0
    assert intervals[0].end.microsecond == 0
