"""Tests for zone-level dimmer shutoff timing and the fade-off sequence."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import DimmerConfig, SwitchConfig
from custom_components.dimmer_lighting.roles.dimmers import DimmerSyncPlan
from custom_components.dimmer_lighting.zone import controller as controller_module


def test_zero_delay_does_not_schedule_dimmer_shutoff(make_zone_controller) -> None:
    """A zero-second setting leaves dimmers on at zero indefinitely."""
    controller = make_zone_controller(dimmer_entities=["light.dimmer"])

    controller.schedule_delayed_dimmer_off(Context())

    controller.entry.async_create_background_task.assert_not_called()


def test_zero_level_application_requests_delayed_shutoff(make_zone_controller) -> None:
    """Applying zero schedules the configured final dimmer shutoff."""
    controller = make_zone_controller(
        light_configs=[],
        switch_configs=[],
        switch_entities=[],
        debug_enabled=False,
        _entity_states=Mock(return_value={}),
        mark_internal_context=Mock(),
        _execute_light_plan=Mock(return_value=[]),
        _execute_dimmer_plan=Mock(return_value=[]),
        schedule_delayed_dimmer_off=Mock(),
    )
    context = Context()

    asyncio.run(
        controller.async_apply_zone_level(pct=0, only_brighten=False, context=context)
    )

    controller.schedule_delayed_dimmer_off.assert_called_once_with(context, revision=1)


def test_positive_delay_schedules_dimmer_shutoff(make_zone_controller) -> None:
    """A positive setting schedules a delayed final turn-off."""
    controller = make_zone_controller(
        dimmer_off_delay_seconds=12, dimmer_entities=["light.dimmer"]
    )
    created = {}

    def create_background_task(hass, coroutine, name):
        created.update(hass=hass, coroutine=coroutine, name=name)
        return Mock()

    controller.entry.async_create_background_task.side_effect = create_background_task

    controller.schedule_delayed_dimmer_off(Context())

    assert created["hass"] is controller.hass
    assert created["name"] == "Test delayed dimmer off"
    created["coroutine"].close()


def test_new_activity_cancels_pending_dimmer_shutoff(make_zone_controller) -> None:
    """A new input cancels the pending final shutoff task."""
    controller = make_zone_controller()
    pending_task = Mock()
    pending_task.done.return_value = False
    controller._pending_dimmer_off_task = pending_task

    controller.cancel_pending_dimmer_off()

    pending_task.cancel.assert_called_once_with()
    assert controller._pending_dimmer_off_task is None


def test_delayed_shutoff_only_targets_dimmers_still_on(make_zone_controller) -> None:
    """The timer turns off available dimmers that remain on when it expires."""
    states = {
        "light.on": State("light.on", "on", {"brightness": 0}),
        "light.off": State("light.off", "off"),
    }
    controller = make_zone_controller(
        dimmer_entities=["light.on", "light.off", "light.missing"],
        hass=SimpleNamespace(states=SimpleNamespace(get=states.get)),
        mark_internal_context=Mock(),
    )
    context = Context()

    with patch(
        "custom_components.dimmer_lighting.zone.controller.async_turn_off_entities",
        new_callable=AsyncMock,
    ) as turn_off:
        asyncio.run(controller._async_delayed_dimmer_off(0, context))

    service_context = turn_off.await_args.kwargs["context"]
    turn_off.assert_awaited_once_with(
        controller.hass,
        ["light.on"],
        zone_name="Test",
        context=service_context,
    )
    assert service_context.id != context.id
    assert service_context.parent_id == context.id
    controller.mark_internal_context.assert_called_once_with(service_context)


def test_internal_command_context_is_a_child_of_external_input(
    make_zone_controller,
) -> None:
    """Internal commands retain event ancestry without consuming its context."""
    controller = make_zone_controller()
    parent_context = Context()

    service_context = controller._new_internal_context(parent_context)

    assert service_context.id != parent_context.id
    assert service_context.parent_id == parent_context.id
    assert controller.is_internal_context(service_context)
    assert not controller.is_internal_context(parent_context)


def test_active_zone_brightness_returns_zone_target(make_zone_controller) -> None:
    """Toggle decisions read the zone's requested target level."""
    controller = make_zone_controller(target_pct=42)

    assert controller.active_zone_brightness() == 42


@pytest.mark.parametrize(
    ("pct", "expected_plan"),
    [
        (30, DimmerSyncPlan(turn_on=("light.dimmer",), turn_on_pct=30)),
        (0, DimmerSyncPlan()),
    ],
)
def test_dimmer_input_syncs_source_to_active_target_but_keeps_it_off_at_zero(
    pct: float,
    expected_plan: DimmerSyncPlan,
    make_zone_controller,
) -> None:
    """An active target corrects the source dimmer; zero leaves it switched off."""
    dimmer = DimmerConfig("light.dimmer", turn_on_brightness=30)
    controller = make_zone_controller(
        dimmer_configs=[dimmer],
        light_configs=[],
        switch_configs=[],
        debug_enabled=False,
        _entity_states=Mock(
            return_value={
                "light.dimmer": State("light.dimmer", "on", {"brightness": 8})
            }
        ),
        mark_internal_context=Mock(),
        _execute_light_plan=Mock(return_value=[]),
        _execute_dimmer_plan=Mock(return_value=[]),
        _execute_switch_plan=Mock(return_value=[]),
    )

    asyncio.run(
        controller._async_apply_zone_level_once(
            pct=pct,
            only_brighten=False,
            context=Context(),
            source_entity_id="light.dimmer",
        )
    )

    assert controller._execute_dimmer_plan.call_args.args[0] == expected_plan


def test_fade_off_dips_then_fades_to_zero(make_zone_controller) -> None:
    """The fade-off sequence dips instantly, then fades to off."""
    controller = make_zone_controller(
        applied_pct=60,
        hold_dim_amount=15,
        fade_off_seconds=30,
    )
    controller.async_apply_zone_level = AsyncMock()
    context = Context()

    asyncio.run(controller.async_fade_off(context))

    first, second = controller.async_apply_zone_level.await_args_list
    assert first.kwargs["pct"] == 45
    assert "transition" not in first.kwargs
    assert second.kwargs["pct"] == 0
    assert second.kwargs["transition"] == 30


def test_fade_off_dips_from_applied_level_during_a_fade(
    make_zone_controller,
) -> None:
    """A repeat hold mid-fade dips from the applied level, not the pending zero."""
    controller = make_zone_controller(
        target_pct=0,
        applied_pct=60,
        hold_dim_amount=15,
        fade_off_seconds=30,
    )
    controller.async_apply_zone_level = AsyncMock()
    context = Context()

    asyncio.run(controller.async_fade_off(context))

    first, _ = controller.async_apply_zone_level.await_args_list
    assert first.kwargs["pct"] == 45


def test_restore_seeds_level_when_no_state_is_readable(make_zone_controller) -> None:
    """A restored value seeds the zone after a restart without device states."""
    controller = make_zone_controller(
        dimmer_configs=[SimpleNamespace(entity_id="light.dimmer")]
    )
    controller.hass = SimpleNamespace(
        states=SimpleNamespace(
            get=lambda entity_id: (
                State(entity_id, "unavailable") if entity_id == "light.dimmer" else None
            )
        )
    )

    controller.restore_applied_level(42)

    assert controller.target_pct == 42
    assert controller.applied_pct == 42


def test_restore_ignored_when_a_state_is_readable(make_zone_controller) -> None:
    """Readable dimmer states win over the restored value."""
    controller = make_zone_controller(
        dimmer_configs=[SimpleNamespace(entity_id="light.dimmer")]
    )
    controller.hass = SimpleNamespace(
        states=SimpleNamespace(
            get=lambda entity_id: (
                State(entity_id, "off") if entity_id == "light.dimmer" else None
            )
        )
    )

    controller.restore_applied_level(42)

    assert controller.target_pct == 0
    assert controller.applied_pct == 0


def test_restore_ignored_once_the_zone_is_active(make_zone_controller) -> None:
    """An already-requested target is never overwritten by restored data."""
    controller = make_zone_controller(_target_revision=1, target_pct=7, applied_pct=7)

    controller.restore_applied_level(42)

    assert controller.target_pct == 7


def test_register_light_entity_publishes_on_state_and_brightness(
    make_zone_controller,
) -> None:
    """The virtual light tracks applied zone brightness and off state."""
    controller = make_zone_controller(applied_pct=50)
    entity = SimpleNamespace(async_write_ha_state=Mock())

    controller.register_light_entity(entity)

    assert entity._attr_is_on is True
    assert entity._attr_brightness == 128
    assert entity._attr_color_mode is ColorMode.BRIGHTNESS
    entity.async_write_ha_state.assert_called_once_with()

    controller.applied_pct = 0
    controller._publish_applied_level()

    assert entity._attr_is_on is False
    assert entity._attr_brightness is None
    assert entity._attr_color_mode is None
    assert entity.async_write_ha_state.call_count == 2


def test_initial_brightness_uses_dimmer_fallback_when_attribute_is_missing(
    make_zone_controller,
) -> None:
    """An already-on dimmer without brightness uses its configured fallback."""
    controller = make_zone_controller(
        dimmer_configs=[DimmerConfig("light.dimmer", turn_on_brightness=35)],
        hass=SimpleNamespace(
            states=SimpleNamespace(
                get=lambda entity_id: (
                    State(entity_id, "on", {}) if entity_id == "light.dimmer" else None
                )
            )
        ),
    )

    assert controller._initial_zone_brightness() == 35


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
    make_zone_controller,
) -> None:
    """Positive levels turn switches on; zero turns them off immediately."""
    controller = make_zone_controller(
        light_configs=[],
        switch_configs=[SwitchConfig(entity_id, 35)],
        switch_entities=[entity_id],
        debug_enabled=False,
        hass=SimpleNamespace(
            states=SimpleNamespace(
                get=lambda candidate: (
                    State(candidate, current_state, {})
                    if candidate == entity_id
                    else None
                )
            )
        ),
        mark_internal_context=Mock(),
    )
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
        service_context = service_call.await_args.kwargs["context"]
        service_call.assert_awaited_once_with(
            controller.hass,
            [entity_id],
            35,
            zone_name="Test",
            context=service_context,
        )
    else:
        service_context = service_call.await_args.kwargs["context"]
        service_call.assert_awaited_once_with(
            controller.hass,
            [entity_id],
            zone_name="Test",
            context=service_context,
        )
    assert service_context.id != context.id
    assert service_context.parent_id == context.id
    controller.mark_internal_context.assert_called_once_with(service_context)
