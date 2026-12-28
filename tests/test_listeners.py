"""Tests for listener filtering and optional ignored-event diagnostics."""

import logging
from types import SimpleNamespace
from unittest.mock import Mock, patch

from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import ButtonConfig
from custom_components.dimmer_lighting.const import (
    CONF_DEBUG_IGNORED_EVENTS,
    CONF_DEBUG_RAW_EVENTS,
)
from custom_components.dimmer_lighting.config_flow import OPTIONS_SCHEMA
from custom_components.dimmer_lighting.zone import listeners as listeners_module
from custom_components.dimmer_lighting.zone.controller import ZoneController


def _setup_listeners(debug_ignored_events: bool = True, debug_raw_events: bool = False):
    button = ButtonConfig.from_subentry({"entity_id": "event.button", "name": "Button"})
    controller = SimpleNamespace(
        debug_enabled=False,
        debug_ignored_events=debug_ignored_events,
        debug_raw_events=debug_raw_events,
        zone_name="Test",
        dimmer_configs=[object()],
        dimmer_by_entity={"light.dimmer": object()},
        switch_configs=[object()],
        switch_by_entity={"light.switch": object()},
        button_configs=[button],
        buttons_by_entity={button.entity_id: button},
        zone_brightness=35,
        input_event_block_reason=Mock(return_value=None),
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
        as_dict=Mock(
            return_value={
                "event_type": "state_changed",
                "data": {"entity_id": entity_id},
                "origin": "LOCAL",
                "context": {"id": "test-context", "parent_id": None},
            }
        ),
        data={
            "entity_id": entity_id,
            "old_state": old_state,
            "new_state": new_state,
        },
        context=Context(),
    )


def test_listener_dispatches_events_without_checking_context() -> None:
    _controller, entry, callbacks = _setup_listeners()
    events = [
        _event("light.dimmer", None, State("light.dimmer", "on", {"brightness": 89})),
        _event("light.switch", None, State("light.switch", "on", {})),
        _event(
            "event.button",
            None,
            State("event.button", "on", {"event_type": "click"}),
        ),
    ]
    scheduled = []

    def record_task(_hass, coroutine, name):
        scheduled.append(name)
        coroutine.close()

    entry.async_create_background_task.side_effect = record_task
    for callback, event in zip(callbacks, events, strict=True):
        callback(event)

    assert scheduled == [
        "Test dimmer event",
        "Test switch event",
        "Test button click",
    ]


def test_listener_discards_blocked_dimmer_and_switch_inputs() -> None:
    controller, entry, callbacks = _setup_listeners()
    controller.input_event_block_reason.return_value = (
        "entity recently commanded by controller"
    )
    dimmer_event = _event(
        "light.dimmer",
        State("light.dimmer", "on", {"brightness": 100}),
        State("light.dimmer", "on", {"brightness": 80}),
    )
    switch_event = _event(
        "light.switch",
        State("light.switch", "on", {}),
        State("light.switch", "off", {}),
    )

    callbacks[0](dimmer_event)
    callbacks[1](switch_event)

    entry.async_create_background_task.assert_not_called()
    checked_entities = [
        call.args[0] for call in controller.input_event_block_reason.call_args_list
    ]
    assert checked_entities == [
        "light.dimmer",
        "light.switch",
    ]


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
    _controller, _entry, callbacks = _setup_listeners(debug_ignored_events=False)
    event = _event(
        "light.switch",
        State("light.switch", "on", {}),
        State("light.switch", "on", {}),
    )

    with caplog.at_level(logging.INFO, logger=listeners_module.DEBUG_LOGGER.name):
        callbacks[1](event)

    assert not any("IGNORED EVENT" in record.getMessage() for record in caplog.records)


def test_raw_event_logging_runs_before_listener_filtering(caplog) -> None:
    _controller, _entry, callbacks = _setup_listeners(debug_raw_events=True)
    event = _event(
        "light.switch",
        State("light.switch", "on", {}),
        State("light.switch", "on", {}),
    )

    with caplog.at_level(logging.INFO, logger=listeners_module.DEBUG_LOGGER.name):
        callbacks[1](event)

    messages = [record.getMessage() for record in caplog.records]
    assert any("RAW EVENT: role=switch" in message for message in messages)
    assert any("test-context" in message for message in messages)
    assert any("IGNORED EVENT: role=switch" in message for message in messages)
    event.as_dict.assert_called_once_with()


def test_controller_defaults_ignored_event_logging_to_disabled() -> None:
    entry = SimpleNamespace(
        title="Test",
        options={},
        get_subentries_of_type=lambda _role: [],
    )

    controller = ZoneController(object(), entry)

    assert controller.debug_ignored_events is False


def test_controller_defaults_raw_event_logging_to_disabled() -> None:
    entry = SimpleNamespace(
        title="Test",
        options={},
        get_subentries_of_type=lambda _role: [],
    )

    controller = ZoneController(object(), entry)

    assert controller.debug_raw_events is False


def test_controller_reads_ignored_event_logging_option() -> None:
    entry = SimpleNamespace(
        title="Test",
        options={CONF_DEBUG_IGNORED_EVENTS: True},
        get_subentries_of_type=lambda _role: [],
    )

    controller = ZoneController(object(), entry)

    assert controller.debug_ignored_events is True


def test_controller_reads_raw_event_logging_option() -> None:
    entry = SimpleNamespace(
        title="Test",
        options={CONF_DEBUG_RAW_EVENTS: True},
        get_subentries_of_type=lambda _role: [],
    )

    controller = ZoneController(object(), entry)

    assert controller.debug_raw_events is True


def test_options_schema_exposes_ignored_event_logging() -> None:
    assert CONF_DEBUG_IGNORED_EVENTS in OPTIONS_SCHEMA.schema


def test_options_schema_exposes_raw_event_logging() -> None:
    assert CONF_DEBUG_RAW_EVENTS in OPTIONS_SCHEMA.schema
