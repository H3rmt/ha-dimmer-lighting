"""Constants for Dimmer Lighting."""

DOMAIN = "dimmer_lighting"

CONF_DIMMER_ENTITIES = "dimmer_entities"
CONF_BACKGROUND_LIGHTS = "background_lights"
CONF_MAIN_LIGHTS = "main_lights"
CONF_WORK_LIGHTS = "work_lights"
CONF_BUTTON_EVENTS = "button_events"

CONF_BACKGROUND_MAX = "background_max"
CONF_MAIN_START = "main_start"
CONF_MAIN_END = "main_end"
CONF_WORK_START = "work_start"
CONF_WORK_END = "work_end"

CONF_BACKGROUND_CURVE = "background_curve"
CONF_MAIN_CURVE = "main_curve"
CONF_WORK_CURVE = "work_curve"
CONF_TURN_ON_BRIGHTNESS = "turn_on_brightness"

CONF_BUTTON_BRIGHTNESS = "button_brightness"
CONF_BUTTON_DOUBLE_BRIGHTNESS = "button_double_brightness"
CONF_HOLD_OFF_DELAY_SECONDS = "hold_off_delay_seconds"
CONF_CLICK_EVENT_TYPE = "click_event_type"
CONF_DOUBLE_CLICK_EVENT_TYPE = "double_click_event_type"
CONF_HOLD_EVENT_TYPE = "hold_event_type"

DEFAULTS = {
    CONF_BACKGROUND_MAX: 20,
    CONF_MAIN_START: 20,
    CONF_MAIN_END: 80,
    CONF_WORK_START: 80,
    CONF_WORK_END: 100,
    CONF_BACKGROUND_CURVE: "linear",
    CONF_MAIN_CURVE: "sqrt",
    CONF_WORK_CURVE: "linear",
    CONF_TURN_ON_BRIGHTNESS: 20,
    CONF_BUTTON_BRIGHTNESS: 20,
    CONF_BUTTON_DOUBLE_BRIGHTNESS: 80,
    CONF_HOLD_OFF_DELAY_SECONDS: 30,
    CONF_CLICK_EVENT_TYPE: "click",
    CONF_DOUBLE_CLICK_EVENT_TYPE: "double_click",
    CONF_HOLD_EVENT_TYPE: "hold",
}
