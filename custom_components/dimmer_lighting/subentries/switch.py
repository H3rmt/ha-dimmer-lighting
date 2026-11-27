"""Switch role configuration flow."""

import probatio
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME
from homeassistant.helpers import selector

from ..const import (
    CONF_SWITCH_TURN_ON_BRIGHTNESS,
    DEFAULT_SWITCH_TURN_ON_BRIGHTNESS,
    SUBENTRY_SWITCH,
)
from .base import RoleSubentryFlow, entity_selector, number_selector

CREATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_ENTITY_ID): entity_selector("switch"),
    }
)
RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENTITY_ID): entity_selector("switch"),
        probatio.Required(
            CONF_SWITCH_TURN_ON_BRIGHTNESS,
            default=DEFAULT_SWITCH_TURN_ON_BRIGHTNESS,
        ): number_selector(1, 100),
    }
)


class SwitchSubentryFlow(RoleSubentryFlow):
    """Configure one on/off switch input for a zone."""

    role_type = SUBENTRY_SWITCH
    create_schema = CREATE_SCHEMA
    reconfigure_schema = RECONFIGURE_SCHEMA
    create_defaults = {
        CONF_SWITCH_TURN_ON_BRIGHTNESS: DEFAULT_SWITCH_TURN_ON_BRIGHTNESS,
    }
