"""Light role configuration flow."""

import probatio
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME
from homeassistant.helpers import selector

from ..const import (
    CONF_CURVE,
    CONF_LIGHT_BRIGHTNESS_MAX,
    CONF_LIGHT_BRIGHTNESS_MIN,
    CONF_RANGE_END,
    CONF_RANGE_START,
    SUBENTRY_LIGHT,
)
from .base import RoleSubentryFlow, entity_selector, number_selector

CURVE_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[
            selector.SelectOptionDict(label="Linear", value="linear"),
            selector.SelectOptionDict(label="Square", value="square"),
            selector.SelectOptionDict(label="Square root", value="sqrt"),
            selector.SelectOptionDict(label="Focus", value="focus"),
        ],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)

CREATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_ENTITY_ID): entity_selector("light"),
        probatio.Required(CONF_RANGE_START, default=0): number_selector(0, 100),
        probatio.Required(CONF_RANGE_END, default=100): number_selector(0, 100),
        probatio.Required(CONF_CURVE, default="linear"): CURVE_SELECTOR,
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MIN, default=2): number_selector(
            1, 100
        ),
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MAX, default=100): number_selector(
            1, 100
        ),
    }
)
RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENTITY_ID): entity_selector("light"),
        probatio.Required(CONF_RANGE_START, default=0): number_selector(0, 100),
        probatio.Required(CONF_RANGE_END, default=100): number_selector(0, 100),
        probatio.Required(CONF_CURVE, default="linear"): CURVE_SELECTOR,
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MIN, default=2): number_selector(
            1, 100
        ),
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MAX, default=100): number_selector(
            1, 100
        ),
    }
)


class LightSubentryFlow(RoleSubentryFlow):
    """Configure one light and its dimmer-to-brightness mapping."""

    role_type = SUBENTRY_LIGHT
    create_schema = CREATE_SCHEMA
    reconfigure_schema = RECONFIGURE_SCHEMA

    def _validate_role(self, user_input: dict) -> bool:
        """Require increasing dimmer and output brightness ranges."""
        return (
            user_input[CONF_RANGE_END] > user_input[CONF_RANGE_START]
            and user_input[CONF_LIGHT_BRIGHTNESS_MAX]
            > user_input[CONF_LIGHT_BRIGHTNESS_MIN]
        )
