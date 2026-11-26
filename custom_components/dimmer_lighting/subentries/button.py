"""Button role configuration flow."""

import probatio
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME
from homeassistant.helpers import selector

from ..const import (
    CONF_BUTTON_DOUBLE_BRIGHTNESS,
    CONF_BUTTON_EVENT_TYPE_CLICK,
    CONF_BUTTON_EVENT_TYPE_DOUBLE,
    CONF_BUTTON_EVENT_TYPE_HOLD,
    CONF_BUTTON_FADE_OUT_ON_HOLD,
    CONF_BUTTON_HOLD_DIM_AMOUNT,
    CONF_BUTTON_HOLD_OFF_DELAY_SECONDS,
    CONF_BUTTON_SINGLE_BRIGHTNESS,
    SUBENTRY_BUTTON,
)
from .base import RoleSubentryFlow, entity_selector, number_selector

CREATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_ENTITY_ID): entity_selector("event"),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_CLICK, default="click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_DOUBLE, default="double_click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_HOLD, default="hold"
        ): selector.TextSelector(),
        probatio.Required(CONF_BUTTON_SINGLE_BRIGHTNESS, default=20): number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_DOUBLE_BRIGHTNESS, default=80): number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_HOLD_DIM_AMOUNT, default=15): number_selector(
            0, 100
        ),
        probatio.Required(CONF_BUTTON_HOLD_OFF_DELAY_SECONDS, default=30): (
            number_selector(0, 300, unit="seconds")
        ),
        probatio.Required(CONF_BUTTON_FADE_OUT_ON_HOLD, default=False): (
            selector.BooleanSelector()
        ),
    }
)
RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENTITY_ID): entity_selector("event"),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_CLICK, default="click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_DOUBLE, default="double_click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_HOLD, default="hold"
        ): selector.TextSelector(),
        probatio.Required(CONF_BUTTON_SINGLE_BRIGHTNESS, default=20): number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_DOUBLE_BRIGHTNESS, default=80): number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_HOLD_DIM_AMOUNT, default=15): number_selector(
            0, 100
        ),
        probatio.Required(CONF_BUTTON_HOLD_OFF_DELAY_SECONDS, default=30): (
            number_selector(0, 300, unit="seconds")
        ),
        probatio.Required(CONF_BUTTON_FADE_OUT_ON_HOLD, default=False): (
            selector.BooleanSelector()
        ),
    }
)


class ButtonSubentryFlow(RoleSubentryFlow):
    """Configure one button event source for a zone."""

    role_type = SUBENTRY_BUTTON
    create_schema = CREATE_SCHEMA
    reconfigure_schema = RECONFIGURE_SCHEMA
