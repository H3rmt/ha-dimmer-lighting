"""Constants for Dimmer Lighting."""

import logging

DOMAIN = "dimmer_lighting"
CONF_DEBUG = "debug"
CONF_DEBUG_IGNORED_EVENTS = "debug_ignored_events"
CONF_DEBUG_RAW_EVENTS = "debug_raw_events"
CONF_DIMMER_OFF_DELAY_SECONDS = "dimmer_off_delay_seconds"
CONF_FADE_OFF_SECONDS = "fade_off_seconds"
CONF_HOLD_DIM_AMOUNT = "hold_dim_amount"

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
DEFAULT_FADE_OFF_SECONDS = 30
DEFAULT_HOLD_DIM_AMOUNT = 15

CONF_BUTTON_EVENT_TYPE_CLICK = "click_event_type"
CONF_BUTTON_EVENT_TYPE_DOUBLE = "double_click_event_type"
CONF_BUTTON_EVENT_TYPE_HOLD = "hold_event_type"
CONF_BUTTON_SINGLE_BRIGHTNESS = "click_brightness"
CONF_BUTTON_DOUBLE_BRIGHTNESS = "double_click_brightness"

DEFAULT_CLICK_EVENT_TYPE = "click"
DEFAULT_DOUBLE_CLICK_EVENT_TYPE = "double_click"
DEFAULT_HOLD_EVENT_TYPE = "hold"
DEFAULT_CLICK_BRIGHTNESS = 30
DEFAULT_DOUBLE_CLICK_BRIGHTNESS = 80

BRIGHTNESS_TOLERANCE_PCT = 1.1

DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
# Every call site is gated by the zone's debug option. Set an explicit level so
# those INFO records are not suppressed by Home Assistant's inherited logger
# level when a user enables per-zone debugging.
DEBUG_LOGGER.setLevel(logging.INFO)
