"""Subscribe to zone entity changes and delegate them to the controller."""

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import async_track_state_change_event

from .const import (
    CONF_BUTTON_EVENT_TYPE_CLICK,
    CONF_BUTTON_EVENT_TYPE_DOUBLE,
    CONF_BUTTON_EVENT_TYPE_HOLD,
)
from .light_actions import brightness_percent
from .zone_controller import ZoneController

_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)


def async_setup_listeners(
    hass: HomeAssistant, entry: ConfigEntry, controller: ZoneController
) -> None:
    """Subscribe to the dimmers and buttons configured in a zone."""
    if controller.debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s debug logging enabled: watching %d dimmers and %d buttons",
            controller.zone_name,
            len(controller.dimmer_entities),
            len(controller.buttons_by_entity),
        )

    if controller.dimmer_entities:

        @callback
        def _dimmer_changed(event: Event[EventStateChangedData]) -> None:
            """Log dimmer changes and delegate calculation to the controller."""
            old_state = event.data["old_state"]
            new_state: State | None = event.data["new_state"]
            if controller.debug_enabled:
                _DEBUG_LOGGER.info(
                    "Zone %s dimmer event: entity=%s old=%s (%s%%) new=%s (%s%%)",
                    controller.zone_name,
                    event.data["entity_id"],
                    old_state.state if old_state is not None else None,
                    brightness_percent(old_state),
                    new_state.state if new_state is not None else None,
                    brightness_percent(new_state),
                )
            entry.async_create_background_task(
                hass,
                controller.async_handle_dimmer_change(
                    event.data["entity_id"],
                    old_state,
                    new_state,
                    event.context,
                ),
                f"{controller.zone_name} dimmer event",
            )

        entry.async_on_unload(
            async_track_state_change_event(
                hass, controller.dimmer_entities, _dimmer_changed
            )
        )

    if controller.buttons_by_entity:

        @callback
        def _button_changed(event: Event[EventStateChangedData]) -> None:
            """Log button events and delegate configured presses."""
            new_state: State | None = event.data["new_state"]
            if new_state is None:
                return
            event_type = new_state.attributes.get("event_type")
            if not isinstance(event_type, str):
                return

            entity_id = event.data["entity_id"]
            button = controller.buttons_by_entity[entity_id]
            if controller.debug_enabled:
                _DEBUG_LOGGER.info(
                    "Zone %s button event: entity=%s state=%s event_type=%s",
                    controller.zone_name,
                    entity_id,
                    new_state.state,
                    event_type,
                )

            if event_type not in (
                button.get(CONF_BUTTON_EVENT_TYPE_CLICK, "click"),
                button.get(CONF_BUTTON_EVENT_TYPE_DOUBLE, "double_click"),
                button.get(CONF_BUTTON_EVENT_TYPE_HOLD, "hold"),
            ):
                return

            entry.async_create_background_task(
                hass,
                controller.button_controller.async_handle_event(
                    entity_id,
                    button,
                    event_type,
                    event.context,
                ),
                f"{controller.zone_name} button {event_type}",
            )

        entry.async_on_unload(
            async_track_state_change_event(
                hass, list(controller.buttons_by_entity), _button_changed
            )
        )
