"""Tests for listener filtering and optional ignored-event diagnostics."""

import logging
from types import SimpleNamespace
from unittest.mock import Mock, patch

from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import ButtonConfig
from custom_components.dimmer_lighting.const import CONF_DEBUG_IGNORED_EVENTS
from custom_components.dimmer_lighting.config_flow import OPTIONS_SCHEMA
from custom_components.dimmer_lighting.zone import listeners as listeners_module
from custom_components.dimmer_lighting.zone.controller import ZoneController


def _setup_listeners(debug_ignored_events: bool = True):
    button = ButtonConfig.from_subentry({"entity_id": "event.button", "name": "Button"})
    controller = SimpleNamespace(
        debug_enabled=False,
        debug_ignored_events=debug_ignored_events,
        zone_name="Test",
        dimmer_configs=[object()],
        dimmer_by_entity={"light.dimmer": object()},
        switch_configs=[object()],
        switch_by_entity={"light.switch": object()},
        button_configs=[button],
        buttons_by_entity={button.entity_id: button},
        is_internal_context=Mock(return_value=False),
    )
    entry = SimpleNamespace(
        async_create_background_task=Mock(),
        async_on_unload=Mock(),
    )
    callbacks = []

    def track_state_change(_hass, _entity_ids, callback):
        callbacks.append(callback)
        return Mock()

    with patch.object(
        listeners_module,
        "async_track_state_change_event",
        side_effect=track_state_change,
    ):
        listeners_module.async_setup_listeners(object(), entry, controller)

    return controller, entry, callbacks


def _event(entity_id: str, old_state: State | None, new_state: State | None):
    return SimpleNamespace(
        data={
            "entity_id": entity_id,
            "old_state": old_state,
            "new_state": new_state,
        },
        context=Context(),
    )


def test_internal_context_events_are_logged_for_each_role(caplog) -> None:
    controller, entry, callbacks = _setup_listeners()
    controller.is_internal_context.return_value = True

    events = [
        _event("light.dimmer", None, State("light.dimmer", "on", {})),
        _event("light.switch", None, State("light.switch", "on", {})),
        _event(
            "event.button",
            None,
            State("event.button", "on", {"event_type": "click"}),
        ),
    ]
    with caplog.at_level(logging.INFO, logger=listeners_module.DEBUG_LOGGER.name):
        for callback, event in zip(callbacks, events, strict=True):
            callback(event)

    ignored = [record.getMessage() for record in caplog.records]
    assert len(ignored) == 3
    assert all("reason=internal context" in message for message in ignored)
    assert {"dimmer", "switch", "button"} == {
        message.split("role=", 1)[1].split()[0] for message in ignored
    }
    entry.async_create_background_task.assert_not_called()


def test_non_context_discard_reasons_are_logged(caplog) -> None:
    _controller, entry, callbacks = _setup_listeners()
    events = [
        _event("light.dimmer", None, State("light.dimmer", "unavailable", {})),
        _event(
            "light.switch",
            State("light.switch", "on", {}),
            State("light.switch", "on", {}),
        ),
        _event(
            "event.button",
            None,
            State("event.button", "on", {"event_type": "not-a-button-event"}),
        ),
    ]

    with caplog.at_level(logging.INFO, logger=listeners_module.DEBUG_LOGGER.name):
        for callback, event in zip(callbacks, events, strict=True):
            callback(event)

    messages = [record.getMessage() for record in caplog.records]
    assert any(
        "role=dimmer" in message and "new state is unavailable" in message
        for message in messages
    )
    assert any(
        "role=switch" in message and "state unchanged" in message
        for message in messages
    )
    assert any(
        "role=button" in message and "unrecognized event type" in message
        for message in messages
    )
    entry.async_create_background_task.assert_not_called()


def test_ignored_event_logging_is_independent_of_regular_debug(caplog) -> None:
    controller, _entry, callbacks = _setup_listeners(debug_ignored_events=False)
    controller.is_internal_context.return_value = True
    event = _event("light.dimmer", None, State("light.dimmer", "on", {}))

    with caplog.at_level(logging.INFO, logger=listeners_module.DEBUG_LOGGER.name):
        callbacks[0](event)

    assert not any("IGNORED EVENT" in record.getMessage() for record in caplog.records)


def test_controller_defaults_ignored_event_logging_to_disabled() -> None:
    entry = SimpleNamespace(
        title="Test",
        options={},
        get_subentries_of_type=lambda _role: [],
    )

    controller = ZoneController(object(), entry)

    assert controller.debug_ignored_events is False


def test_controller_reads_ignored_event_logging_option() -> None:
    entry = SimpleNamespace(
        title="Test",
        options={CONF_DEBUG_IGNORED_EVENTS: True},
        get_subentries_of_type=lambda _role: [],
    )

    controller = ZoneController(object(), entry)

    assert controller.debug_ignored_events is True


def test_options_schema_exposes_ignored_event_logging() -> None:
    assert CONF_DEBUG_IGNORED_EVENTS in OPTIONS_SCHEMA.schema
