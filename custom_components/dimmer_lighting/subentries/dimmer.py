"""Dimmer role configuration flow."""

import probatio
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME
from homeassistant.helpers import selector

from ..const import (
    CONF_DIMMER_TURN_ON_BRIGHTNESS,
    DEFAULT_TURN_ON_BRIGHTNESS,
    SUBENTRY_DIMMER,
)
from .base import RoleSubentryFlow, entity_selector, number_selector

CREATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_ENTITY_ID): entity_selector("light"),
        probatio.Required(
            CONF_DIMMER_TURN_ON_BRIGHTNESS, default=DEFAULT_TURN_ON_BRIGHTNESS
        ): (number_selector(1, 100)),
    }
)
RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENTITY_ID): entity_selector("light"),
        probatio.Required(
            CONF_DIMMER_TURN_ON_BRIGHTNESS, default=DEFAULT_TURN_ON_BRIGHTNESS
        ): (number_selector(1, 100)),
    }
)


class DimmerSubentryFlow(RoleSubentryFlow):
    """Configure one dimmer input for a zone."""

    role_type = SUBENTRY_DIMMER
    create_schema = CREATE_SCHEMA
    reconfigure_schema = RECONFIGURE_SCHEMA
