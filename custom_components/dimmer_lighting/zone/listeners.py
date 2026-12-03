"""Subscribe to zone entity changes and delegate them to their handlers."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import (
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers.event import async_track_state_change_event

from ..const import DEBUG_LOGGER
from ..roles.buttons import async_handle_button_event, is_recognized_event
from ..roles.dimmers import async_handle_dimmer_change
from ..roles.switches import async_handle_switch_change
from ..utils import brightness_percent
from .controller import ZoneController


def async_setup_listeners(
    hass: HomeAssistant, entry: ConfigEntry, controller: ZoneController
) -> None:
    """Subscribe to the dimmers, switches, and buttons configured in a zone."""
    if controller.debug_enabled:
        DEBUG_LOGGER.info(
            "Zone %s debug logging enabled: watching %d dimmers, %d switches, "
            "and %d buttons",
            controller.zone_name,
            len(controller.dimmer_entities),
            len(controller.switch_entities),
            len(controller.buttons_by_entity),
        )

    if controller.dimmer_entities:

        @callback
        def _dimmer_changed(event: Event[EventStateChangedData]) -> None:
            """Log dimmer changes and delegate calculation to the controller."""
            old_state: State | None = event.data["old_state"]
            new_state: State | None = event.data["new_state"]
            if controller.debug_enabled:
                DEBUG_LOGGER.info(
                    "Zone %s dimmer event: entity=%s context=%s internal=%s "
                    "old_state=%s old_brightness_pct=%s "
                    "new_state=%s new_brightness_pct=%s",
                    controller.zone_name,
                    event.data["entity_id"],
                    event.context.id,
                    controller.is_internal_context(event.context),
                    old_state.state if old_state is not None else None,
                    brightness_percent(old_state),
                    new_state.state if new_state is not None else None,
                    brightness_percent(new_state),
                )
            if new_state is not None and new_state.state not in {
                "unknown",
                "unavailable",
            }:
                if controller.is_internal_context(event.context):
                    return
                if controller.defer_dimmer_change(
                    event.data["entity_id"],
                    old_state,
                    new_state,
                    event.context,
                ):
                    return
                controller.note_external_activity(event.context)
            entry.async_create_background_task(
                hass,
                async_handle_dimmer_change(
                    controller,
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

    if controller.switch_entities:

        @callback
        def _switch_changed(event: Event[EventStateChangedData]) -> None:
            """Log switch changes and delegate them to the switch role."""
            old_state: State | None = event.data["old_state"]
            new_state: State | None = event.data["new_state"]
            if controller.debug_enabled:
                DEBUG_LOGGER.info(
                    "Zone %s switch event: entity=%s old_state=%s new_state=%s",
                    controller.zone_name,
                    event.data["entity_id"],
                    old_state.state if old_state is not None else None,
                    new_state.state if new_state is not None else None,
                )
            if (
                new_state is not None
                and new_state.state in {"on", "off"}
                and (old_state is None or old_state.state != new_state.state)
            ):
                controller.note_external_activity(event.context)
            entry.async_create_background_task(
                hass,
                async_handle_switch_change(
                    controller,
                    event.data["entity_id"],
                    old_state,
                    new_state,
                    event.context,
                ),
                f"{controller.zone_name} switch event",
            )

        entry.async_on_unload(
            async_track_state_change_event(
                hass, controller.switch_entities, _switch_changed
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
                DEBUG_LOGGER.info(
                    "Zone %s button event: entity=%s state=%s event_type=%s",
                    controller.zone_name,
                    entity_id,
                    new_state.state,
                    event_type,
                )

            if not is_recognized_event(button, event_type):
                return

            controller.note_external_activity(event.context)
            entry.async_create_background_task(
                hass,
                async_handle_button_event(
                    controller,
                    button,
                    entity_id,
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
