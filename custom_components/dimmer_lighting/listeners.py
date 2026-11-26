"""Subscribe to zone dimmer and button entities, then dispatch events."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import async_track_state_change_event

from .button_actions import ButtonActions
from .const import (
    CONF_BUTTON_EVENT_TYPE_CLICK,
    CONF_BUTTON_EVENT_TYPE_DOUBLE,
    CONF_BUTTON_EVENT_TYPE_HOLD,
    SUBENTRY_BUTTON,
    SUBENTRY_DIMMER,
)
from .light_actions import brightness_percent

_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)


def async_setup_listeners(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Subscribe to the configured entities for one zone."""
    dimmer_entities = [
        subentry.data[CONF_ENTITY_ID]
        for subentry in entry.get_subentries_of_type(SUBENTRY_DIMMER)
    ]
    buttons_by_entity = {
        subentry.data[CONF_ENTITY_ID]: subentry
        for subentry in entry.get_subentries_of_type(SUBENTRY_BUTTON)
    }
    debug_enabled = entry.runtime_data.debug_enabled
    zone_name = entry.title
    button_actions = ButtonActions(
        hass,
        entry,
        dimmer_entities,
        zone_name,
        debug_enabled,
    )

    if debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s debug logging enabled: watching %d dimmers and %d buttons",
            zone_name,
            len(dimmer_entities),
            len(buttons_by_entity),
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
                brightness_percent(old_state),
                new_state.state if new_state is not None else None,
                brightness_percent(new_state),
            )

        entry.async_on_unload(
            async_track_state_change_event(hass, dimmer_entities, _dimmer_changed)
        )

    button_entities = list(buttons_by_entity)
    if not button_entities:
        return

    @callback
    def _button_changed(event: Event[EventStateChangedData]) -> None:
        """Log button entity changes and dispatch recognized presses."""
        new_state: State | None = event.data["new_state"]
        if new_state is None:
            return

        event_type = new_state.attributes.get("event_type")
        if not isinstance(event_type, str):
            return

        entity_id = event.data["entity_id"]
        button = buttons_by_entity[entity_id]
        if debug_enabled:
            _DEBUG_LOGGER.info(
                "Zone %s button event received: entity=%s state=%s event_type=%s",
                zone_name,
                entity_id,
                new_state.state,
                event_type,
            )

        if event_type not in (
            button.data[CONF_BUTTON_EVENT_TYPE_CLICK],
            button.data[CONF_BUTTON_EVENT_TYPE_DOUBLE],
            button.data[CONF_BUTTON_EVENT_TYPE_HOLD],
        ):
            return

        entry.async_create_background_task(
            hass,
            button_actions.async_handle_event(
                entity_id,
                button.data,
                event_type,
                event.context,
            ),
            f"{zone_name} button {event_type}",
        )

    entry.async_on_unload(
        async_track_state_change_event(hass, button_entities, _button_changed)
    )
