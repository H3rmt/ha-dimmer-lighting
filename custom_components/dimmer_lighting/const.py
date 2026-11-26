"""Constants for Dimmer Lighting."""

DOMAIN = "dimmer_lighting"
CONF_DEBUG = "debug"

SUBENTRY_DIMMER = "dimmer"
SUBENTRY_LIGHT = "light"
SUBENTRY_BUTTON = "button"

CONF_RANGE_START = "range_start"
CONF_RANGE_END = "range_end"
CONF_CURVE = "curve"
CONF_LIGHT_BRIGHTNESS_MIN = "brightness_min"
CONF_LIGHT_BRIGHTNESS_MAX = "brightness_max"

CONF_DIMMER_TURN_ON_BRIGHTNESS = "turn_on_brightness"

CONF_BUTTON_EVENT_TYPE_CLICK = "click_event_type"
CONF_BUTTON_EVENT_TYPE_DOUBLE = "double_click_event_type"
CONF_BUTTON_EVENT_TYPE_HOLD = "hold_event_type"
CONF_BUTTON_SINGLE_BRIGHTNESS = "click_brightness"
CONF_BUTTON_DOUBLE_BRIGHTNESS = "double_click_brightness"
CONF_BUTTON_HOLD_DIM_AMOUNT = "hold_dim_amount"
CONF_BUTTON_HOLD_OFF_DELAY_SECONDS = "hold_off_delay_seconds"
CONF_BUTTON_FADE_OUT_ON_HOLD = "fade_out_on_hold"

BUTTON_TOGGLE_MARGIN_PCT = 1.0
