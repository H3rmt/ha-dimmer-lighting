"""State listeners for a Dimmer Lighting zone."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import (
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_BUTTON_DOUBLE_BRIGHTNESS,
    CONF_BUTTON_EVENT_TYPE_CLICK,
    CONF_BUTTON_EVENT_TYPE_DOUBLE,
    CONF_BUTTON_SINGLE_BRIGHTNESS,
    SUBENTRY_BUTTON,
    SUBENTRY_DIMMER,
)

_LOGGER = logging.getLogger(__name__)
_DEBUG_LOGGER = logging.getLogger(f"{__package__}.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)


def _brightness_percent(state: State | None) -> float | None:
    """Return a light state's brightness attribute as a percentage."""
    if state is None:
        return None

    brightness = state.attributes.get("brightness")
    if brightness is None:
        return None
    return round(float(brightness) * 100 / 255, 1)


def async_setup_listeners(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Listen to configured dimmer and button entities for this zone."""
    dimmer_entities = [
        subentry.data[CONF_ENTITY_ID]
        for subentry in entry.get_subentries_of_type(SUBENTRY_DIMMER)
    ]
    buttons_by_entity = {
        subentry.data[CONF_ENTITY_ID]: subentry
        for subentry in entry.get_subentries_of_type(SUBENTRY_BUTTON)
    }
    button_entities = list(buttons_by_entity)
    debug_enabled = entry.runtime_data.debug_enabled
    zone_name = entry.title

    if debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s debug logging enabled: watching %d dimmers and %d buttons",
            zone_name,
            len(dimmer_entities),
            len(button_entities),
        )

    if dimmer_entities:

        @callback
        def _dimmer_changed(event: Event[EventStateChangedData]) -> None:
            """Log a dimmer state or brightness change when debugging is enabled."""
            if not debug_enabled:
                return

            old_state = event.data["old_state"]
            new_state = event.data["new_state"]
            _DEBUG_LOGGER.info(
                "Zone %s dimmer update: entity=%s old=%s (%s%%) new=%s (%s%%)",
                zone_name,
                event.data["entity_id"],
                old_state.state if old_state is not None else None,
                _brightness_percent(old_state),
                new_state.state if new_state is not None else None,
                _brightness_percent(new_state),
            )

        entry.async_on_unload(
            async_track_state_change_event(hass, dimmer_entities, _dimmer_changed)
        )

    if button_entities:

        @callback
        def _button_changed(event: Event[EventStateChangedData]) -> None:
            """Log a button event entity update when debugging is enabled."""
            if not debug_enabled:
                return

            new_state = event.data["new_state"]
            if new_state is None:
                return

            event_type = new_state.attributes.get("event_type")
            _DEBUG_LOGGER.info(
                "Zone %s button update: entity=%s state=%s event_type=%s",
                zone_name,
                event.data["entity_id"],
                new_state.state,
                new_state.attributes.get("event_type"),
            )

            button = buttons_by_entity[event.data["entity_id"]]
            if event_type == button.data[CONF_BUTTON_EVENT_TYPE_CLICK]:
                brightness_pct = button.data[CONF_BUTTON_SINGLE_BRIGHTNESS]
            elif event_type == button.data[CONF_BUTTON_EVENT_TYPE_DOUBLE]:
                brightness_pct = button.data[CONF_BUTTON_DOUBLE_BRIGHTNESS]
            else:
                return

            if not dimmer_entities:
                _LOGGER.warning(
                    "Zone %s received %s from %s but has no configured dimmers",
                    zone_name,
                    event_type,
                    event.data["entity_id"],
                )
                return

            if debug_enabled:
                _DEBUG_LOGGER.info(
                    "Zone %s applying button brightness %s%% to dimmers %s",
                    zone_name,
                    brightness_pct,
                    dimmer_entities,
                )
            hass.async_create_task(
                _set_dimmer_brightness(
                    hass,
                    dimmer_entities,
                    brightness_pct,
                    zone_name=zone_name,
                    event_context=event.context,
                )
            )

        entry.async_on_unload(
            async_track_state_change_event(hass, button_entities, _button_changed)
        )


async def _set_dimmer_brightness(
    hass: HomeAssistant,
    dimmer_entities: list[str],
    brightness_pct: float,
    *,
    zone_name: str,
    event_context: Context,
) -> None:
    """Apply a configured button level to the zone's dimmer lights."""
    try:
        await hass.services.async_call(
            "light",
            "turn_on",
            {"entity_id": dimmer_entities, "brightness_pct": brightness_pct},
            blocking=True,
            context=event_context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to set dimmers %s to %s%%",
            zone_name,
            dimmer_entities,
            brightness_pct,
        )
