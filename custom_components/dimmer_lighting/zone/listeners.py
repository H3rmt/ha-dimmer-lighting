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
from ..roles.buttons import handle_button_event
from ..roles.dimmers import handle_dimmer_change
from ..roles.switches import handle_switch_change
from .controller import ZoneController


def async_setup_listeners(
    hass: HomeAssistant, entry: ConfigEntry, controller: ZoneController
) -> None:
    """Subscribe to the dimmers, switches, and buttons configured in a zone."""
    if controller.debug_enabled:
        DEBUG_LOGGER.info(
            "[%s] DEBUG ENABLED: watching %d dimmers, %d switches, and %d buttons",
            controller.zone_name,
            len(controller.dimmer_configs),
            len(controller.switch_configs),
            len(controller.button_configs),
        )

    if len(controller.dimmer_configs) != 0:

        @callback
        def _dimmer_changed(event: Event[EventStateChangedData]) -> None:
            """Log dimmer changes and delegate calculation to the controller."""
            old_state: State | None = event.data["old_state"]
            new_state: State | None = event.data["new_state"]
            if controller.is_internal_context(event.context):
                return
            if new_state is None or new_state.state in {"unknown", "unavailable"}:
                return
            entry.async_create_background_task(
                hass,
                handle_dimmer_change(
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
                hass, controller.dimmer_by_entity.keys(), _dimmer_changed
            )
        )

    if len(controller.switch_configs) != 0:

        @callback
        def _switch_changed(event: Event[EventStateChangedData]) -> None:
            """Log switch changes and delegate them to the switch role."""
            old_state: State | None = event.data["old_state"]
            new_state: State | None = event.data["new_state"]
            if controller.is_internal_context(event.context):
                return
            if new_state is None or new_state.state not in {"on", "off"}:
                return
            if old_state is not None and old_state.state == new_state.state:
                return
            entry.async_create_background_task(
                hass,
                handle_switch_change(
                    controller,
                    event.data["entity_id"],
                    new_state,
                    event.context,
                ),
                f"{controller.zone_name} switch event",
            )

        entry.async_on_unload(
            async_track_state_change_event(
                hass, controller.switch_by_entity.keys(), _switch_changed
            )
        )

    if len(controller.button_configs) != 0:

        @callback
        def _button_changed(event: Event[EventStateChangedData]) -> None:
            """Log button events and delegate configured presses."""
            new_state: State | None = event.data["new_state"]
            if controller.is_internal_context(event.context):
                return
            if new_state is None or new_state.state in {"unknown", "unavailable"}:
                return
            event_type = new_state.attributes.get("event_type")
            entity_id = event.data["entity_id"]
            button = controller.buttons_by_entity[entity_id]
            if not isinstance(event_type, str) or event_type not in (
                button.click_event_type,
                button.double_click_event_type,
                button.hold_event_type,
            ):
                return
            entry.async_create_background_task(
                hass,
                handle_button_event(
                    controller,
                    entity_id,
                    event_type,
                    event.context,
                ),
                f"{controller.zone_name} button {event_type}",
            )

        entry.async_on_unload(
            async_track_state_change_event(
                hass, controller.buttons_by_entity.keys(), _button_changed
            )
        )
