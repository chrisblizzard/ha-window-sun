"""Constants for the Window Sun integration."""

from datetime import timedelta

DOMAIN = "window_sun"

CONF_WINDOW_AZIMUTH = "window_azimuth"
CONF_GLASS_HEIGHT = "glass_height"
CONF_OVERHANG_DEPTH = "overhang_depth"
CONF_OVERHANG_HEIGHT = "overhang_height"
CONF_HORIZON = "horizon_profile"

UPDATE_INTERVAL = timedelta(minutes=1)
SEARCH_DAYS = 3
