"""Constants for Dimmer Lighting."""

import logging

DOMAIN = "dimmer_lighting"
CONF_DEBUG = "debug"
CONF_DIMMER_OFF_DELAY_SECONDS = "dimmer_off_delay_seconds"

SUBENTRY_DIMMER = "dimmer"
SUBENTRY_LIGHT = "light"
SUBENTRY_BUTTON = "button"
SUBENTRY_SWITCH = "switch"

CONF_RANGE_START = "range_start"
CONF_RANGE_END = "range_end"
CONF_CURVE = "curve"
CONF_LIGHT_BRIGHTNESS_MIN = "brightness_min"
CONF_LIGHT_BRIGHTNESS_MAX = "brightness_max"

CONF_DIMMER_TURN_ON_BRIGHTNESS = "turn_on_brightness"
CONF_SWITCH_TURN_ON_BRIGHTNESS = "turn_on_brightness"

DEFAULT_TURN_ON_BRIGHTNESS = 30
DEFAULT_SWITCH_TURN_ON_BRIGHTNESS = 30
DEFAULT_DIMMER_OFF_DELAY_SECONDS = 5

CONF_BUTTON_EVENT_TYPE_CLICK = "click_event_type"
CONF_BUTTON_EVENT_TYPE_DOUBLE = "double_click_event_type"
CONF_BUTTON_EVENT_TYPE_HOLD = "hold_event_type"
CONF_BUTTON_SINGLE_BRIGHTNESS = "click_brightness"
CONF_BUTTON_DOUBLE_BRIGHTNESS = "double_click_brightness"
CONF_BUTTON_HOLD_DIM_AMOUNT = "hold_dim_amount"
CONF_BUTTON_HOLD_OFF_DELAY_SECONDS = "hold_off_delay_seconds"
CONF_BUTTON_FADE_OUT_ON_HOLD = "fade_out_on_hold"

DEFAULT_CLICK_EVENT_TYPE = "click"
DEFAULT_DOUBLE_CLICK_EVENT_TYPE = "double_click"
DEFAULT_HOLD_EVENT_TYPE = "hold"
DEFAULT_CLICK_BRIGHTNESS = 30
DEFAULT_DOUBLE_CLICK_BRIGHTNESS = 80
DEFAULT_HOLD_DIM_AMOUNT = 15
DEFAULT_HOLD_OFF_DELAY_SECONDS = 30

BRIGHTNESS_TOLERANCE_PCT = 1.0

DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
