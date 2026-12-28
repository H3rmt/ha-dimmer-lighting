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


def _log_raw_event(
    controller: ZoneController,
    event: Event[EventStateChangedData],
    role: str,
) -> None:
    """Log the complete incoming Home Assistant event before filtering it."""
    if not controller.debug_raw_events:
        return

    DEBUG_LOGGER.info(
        "[%s] RAW EVENT: role=%s event=%s",
        controller.zone_name,
        role,
        event.as_dict(),
    )


def _log_ignored_event(
    controller: ZoneController,
    event: Event[EventStateChangedData],
    role: str,
    reason: str,
) -> None:
    """Log a state event skipped by a role listener when requested."""
    if not controller.debug_ignored_events:
        return

    old_state: State | None = event.data.get("old_state")
    new_state: State | None = event.data.get("new_state")
    event_type = (
        new_state.attributes.get("event_type") if new_state is not None else None
    )
    old_brightness = (
        old_state.attributes.get("brightness") if old_state is not None else None
    )
    new_brightness = (
        new_state.attributes.get("brightness") if new_state is not None else None
    )
    DEBUG_LOGGER.info(
        "[%s] IGNORED EVENT: role=%s entity=%s reason=%s old_state=%s "
        "new_state=%s old_brightness=%s new_brightness=%s event_type=%s "
        "context_id=%s parent_id=%s",
        controller.zone_name,
        role,
        event.data.get("entity_id"),
        reason,
        old_state.state if old_state is not None else None,
        new_state.state if new_state is not None else None,
        old_brightness,
        new_brightness,
        event_type,
        event.context.id,
        event.context.parent_id,
    )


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
            _log_raw_event(controller, event, "dimmer")
            old_state: State | None = event.data["old_state"]
            new_state: State | None = event.data["new_state"]
            if new_state is None:
                _log_ignored_event(controller, event, "dimmer", "missing new state")
                return
            if new_state.state in {"unknown", "unavailable"}:
                _log_ignored_event(
                    controller, event, "dimmer", f"new state is {new_state.state}"
                )
                return
            block_reason = controller.input_event_block_reason(event.data["entity_id"])
            if block_reason is not None:
                _log_ignored_event(controller, event, "dimmer", block_reason)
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
            _log_raw_event(controller, event, "switch")
            old_state: State | None = event.data["old_state"]
            new_state: State | None = event.data["new_state"]
            if new_state is None:
                _log_ignored_event(controller, event, "switch", "missing new state")
                return
            if new_state.state not in {"on", "off"}:
                _log_ignored_event(
                    controller, event, "switch", f"new state is {new_state.state}"
                )
                return
            if old_state is not None and old_state.state == new_state.state:
                _log_ignored_event(controller, event, "switch", "state unchanged")
                return
            block_reason = controller.input_event_block_reason(event.data["entity_id"])
            if block_reason is not None:
                _log_ignored_event(controller, event, "switch", block_reason)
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
            _log_raw_event(controller, event, "button")
            new_state: State | None = event.data["new_state"]
            if new_state is None:
                _log_ignored_event(controller, event, "button", "missing new state")
                return
            if new_state.state in {"unknown", "unavailable"}:
                _log_ignored_event(
                    controller, event, "button", f"new state is {new_state.state}"
                )
                return
            event_type = new_state.attributes.get("event_type")
            entity_id = event.data["entity_id"]
            button = controller.buttons_by_entity[entity_id]
            if not isinstance(event_type, str):
                _log_ignored_event(
                    controller, event, "button", "missing or invalid event type"
                )
                return
            if event_type not in (
                button.click_event_type,
                button.double_click_event_type,
                button.hold_event_type,
            ):
                _log_ignored_event(
                    controller, event, "button", f"unrecognized event type {event_type}"
                )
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
