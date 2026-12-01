"""Tests for zone-level dimmer shutoff timing."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import SwitchConfig
from custom_components.dimmer_lighting.zone import controller as controller_module
from custom_components.dimmer_lighting.zone.controller import ZoneController


def _controller() -> ZoneController:
    """Build a controller shell for isolated timer tests."""
    controller = object.__new__(ZoneController)
    controller.dimmer_off_delay_seconds = 0
    controller.transition_duration_seconds = 0
    controller.delayed_off_seconds = 30
    controller.dimmer_configs = []
    controller.dimmer_entities = ["light.dimmer"]
    controller.switch_configs = []
    controller.switch_entities = []
    controller._pending_off_task = None
    controller._pending_dimmer_off_task = None
    controller._target_revision = 0
    controller._activity_revision = 0
    controller._pending_target = None
    controller._target_changed = asyncio.Event()
    controller._target_worker = None
    controller._number_entity = None
    controller.target_pct = 0
    controller.applied_pct = 0
    controller.lock = asyncio.Lock()
    controller.entry = SimpleNamespace(async_create_background_task=Mock())
    controller.hass = object()
    controller.zone_name = "Test"
    return controller


def test_zero_delay_does_not_schedule_dimmer_shutoff() -> None:
    """A zero-second setting leaves dimmers on at zero indefinitely."""
    controller = _controller()

    controller.schedule_delayed_dimmer_off(Context())

    controller.entry.async_create_background_task.assert_not_called()


def test_zero_level_application_requests_delayed_shutoff() -> None:
    """Applying zero schedules the configured final dimmer shutoff."""
    controller = _controller()
    controller.light_configs = []
    controller.dimmer_configs = []
    controller.switch_configs = []
    controller.switch_entities = []
    controller.debug_enabled = False
    controller._entity_states = Mock(return_value={})
    controller.mark_internal_context = Mock()
    controller._execute_light_plan = Mock(return_value=[])
    controller._execute_dimmer_plan = Mock(return_value=[])
    controller.schedule_delayed_dimmer_off = Mock()
    context = Context()

    asyncio.run(
        controller.async_apply_zone_level(pct=0, only_brighten=False, context=context)
    )

    controller.schedule_delayed_dimmer_off.assert_called_once_with(
        context, revision=1
    )


def test_positive_delay_schedules_dimmer_shutoff() -> None:
    """A positive setting schedules a delayed final turn-off."""
    controller = _controller()
    controller.dimmer_off_delay_seconds = 12
    created = {}

    def create_background_task(hass, coroutine, name):
        created.update(hass=hass, coroutine=coroutine, name=name)
        return Mock()

    controller.entry.async_create_background_task.side_effect = create_background_task

    controller.schedule_delayed_dimmer_off(Context())

    assert created["hass"] is controller.hass
    assert created["name"] == "Test delayed dimmer off"
    created["coroutine"].close()


def test_new_activity_cancels_pending_dimmer_shutoff() -> None:
    """A new input cancels the pending final shutoff task."""
    controller = _controller()
    pending_task = Mock()
    pending_task.done.return_value = False
    controller._pending_dimmer_off_task = pending_task

    controller.cancel_pending_off()

    pending_task.cancel.assert_called_once_with()
    assert controller._pending_dimmer_off_task is None


def test_delayed_shutoff_only_targets_dimmers_still_on() -> None:
    """The timer turns off available dimmers that remain on when it expires."""
    controller = _controller()
    controller.dimmer_entities = ["light.on", "light.off", "light.missing"]
    states = {
        "light.on": State("light.on", "on", {"brightness": 0}),
        "light.off": State("light.off", "off"),
    }
    controller.hass = SimpleNamespace(states=SimpleNamespace(get=states.get))
    controller.lock = asyncio.Lock()
    controller.target_pct = 0
    controller._target_revision = 0
    controller._activity_revision = 0
    controller.mark_internal_context = Mock()
    context = Context()

    with patch(
        "custom_components.dimmer_lighting.zone.controller.async_turn_off_entities",
        new_callable=AsyncMock,
    ) as turn_off:
        asyncio.run(controller._async_delayed_dimmer_off(0, context))

    turn_off.assert_awaited_once_with(
        controller.hass,
        ["light.on"],
        zone_name="Test",
        context=context,
    )
    controller.mark_internal_context.assert_called_once_with(context)


def test_active_zone_brightness_uses_on_switch_when_no_dimmers_are_on() -> None:
    """Buttons can read the configured zone level from a switch-only zone."""
    controller = _controller()
    controller.dimmer_configs = []
    controller.target_pct = 42
    controller.switch_configs = [SwitchConfig("light.wall", "Wall", 42)]
    controller.hass = SimpleNamespace(
        states=SimpleNamespace(
            get=lambda entity_id: (
                State(entity_id, "on", {}) if entity_id == "light.wall" else None
            )
        )
    )

    assert controller.active_zone_brightness() == 42


@pytest.mark.parametrize(
    ("pct", "current_state", "entity_id", "force_entity", "service"),
    [
        (35, "off", "light.wall", None, "async_turn_on_entities"),
        (0, "on", "light.wall", None, "async_turn_off_entities"),
        (42, "on", "light.wall", "light.wall", "async_turn_on_entities"),
    ],
)
def test_zone_level_syncs_switch_on_and_off(
    pct: float,
    current_state: str,
    entity_id: str,
    force_entity: str | None,
    service: str,
) -> None:
    """Positive levels turn switches on; zero turns them off immediately."""
    controller = _controller()
    controller.light_configs = []
    controller.dimmer_configs = []
    controller.switch_configs = [SwitchConfig(entity_id, "Wall", 35)]
    controller.switch_entities = [entity_id]
    controller.debug_enabled = False
    controller.hass = SimpleNamespace(
        states=SimpleNamespace(
            get=lambda entity_id: (
                State(entity_id, current_state, {})
                if entity_id == controller.switch_entities[0]
                else None
            )
        )
    )
    controller.mark_internal_context = Mock()
    context = Context()
    with patch.object(
        controller_module, service, new_callable=AsyncMock
    ) as service_call:
        apply_kwargs = {
            "pct": pct,
            "only_brighten": False,
            "context": context,
        }
        if force_entity is not None:
            apply_kwargs["force_switch_on_entity_id"] = force_entity
        asyncio.run(controller.async_apply_zone_level(**apply_kwargs))

    if service == "async_turn_on_entities":
        service_call.assert_awaited_once_with(
            controller.hass,
            [entity_id],
            35,
            zone_name="Test",
            context=context,
        )
    else:
        service_call.assert_awaited_once_with(
            controller.hass,
            [entity_id],
            zone_name="Test",
            context=context,
        )
