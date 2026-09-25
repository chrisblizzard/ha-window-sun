"""Config flow for the Window Sun integration."""

from collections.abc import Mapping
from typing import Any, cast

from homeassistant.const import CONF_NAME, DEGREE, UnitOfLength
from homeassistant.helpers import selector
from homeassistant.helpers.schema_config_entry_flow import (
    SchemaCommonFlowHandler,
    SchemaConfigFlowHandler,
    SchemaFlowError,
    SchemaFlowFormStep,
)
import voluptuous as vol

from .const import (
    CONF_GLASS_HEIGHT,
    CONF_HORIZON,
    CONF_OVERHANG_DEPTH,
    CONF_OVERHANG_HEIGHT,
    CONF_WINDOW_AZIMUTH,
    DOMAIN,
)
from .geometry import HorizonParseError, parse_horizon


def _length_selector(minimum: float) -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            step=0.1,
            unit_of_measurement=UnitOfLength.INCHES,
            mode=selector.NumberSelectorMode.BOX,
        )
    )


OPTIONS_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_WINDOW_AZIMUTH): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=359.9,
                step=0.1,
                unit_of_measurement=DEGREE,
                mode=selector.NumberSelectorMode.BOX,
            )
        ),
        vol.Required(CONF_GLASS_HEIGHT): _length_selector(0.1),
        vol.Required(CONF_OVERHANG_DEPTH): _length_selector(0),
        vol.Required(CONF_OVERHANG_HEIGHT): _length_selector(0),
        vol.Optional(CONF_HORIZON, default=""): selector.TextSelector(),
    }
)

CONFIG_SCHEMA = vol.Schema({vol.Required(CONF_NAME): selector.TextSelector()}).extend(
    OPTIONS_SCHEMA.schema
)


async def _validate_horizon(
    handler: SchemaCommonFlowHandler, user_input: dict[str, Any]
) -> dict[str, Any]:
    """Reject horizon profiles that don't parse."""
    try:
        parse_horizon(user_input.get(CONF_HORIZON, ""))
    except HorizonParseError as err:
        raise SchemaFlowError("invalid_horizon") from err
    return user_input


CONFIG_FLOW = {
    "user": SchemaFlowFormStep(CONFIG_SCHEMA, validate_user_input=_validate_horizon)
}
OPTIONS_FLOW = {
    "init": SchemaFlowFormStep(OPTIONS_SCHEMA, validate_user_input=_validate_horizon)
}


class WindowSunConfigFlowHandler(SchemaConfigFlowHandler, domain=DOMAIN):
    """Handle a config or options flow for Window Sun."""

    config_flow = CONFIG_FLOW
    options_flow = OPTIONS_FLOW
    options_flow_reloads = True

    def async_config_entry_title(self, options: Mapping[str, Any]) -> str:
        """Use the window name as the entry title."""
        return cast(str, options[CONF_NAME])
