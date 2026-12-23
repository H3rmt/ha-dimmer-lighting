"""Tests for zone-level coordination, dimmer shutoff, and fade behavior."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import (
    DimmerConfig,
    LightConfig,
    SwitchConfig,
)
from custom_components.dimmer_lighting.roles.dimmers import DimmerPlanEntry
from custom_components.dimmer_lighting.roles.lights import LightPlanEntry
from custom_components.dimmer_lighting.roles.switches import SwitchPlanEntry
from custom_components.dimmer_lighting.zone import controller as controller_module


def test_zero_delay_does_not_schedule_dimmer_shutoff(make_zone_controller) -> None:
    controller = make_zone_controller(
        dimmer_configs=[DimmerConfig("light.dimmer", 30)],
        dimmer_by_entity={"light.dimmer": DimmerConfig("light.dimmer", 30)},
    )

    asyncio.run(
        controller.apply_zone_level(
            0,
            context=Context(),
            source_entity_id="light.dimmer",
        )
    )

    controller.entry.async_create_background_task.assert_not_called()


def test_positive_delay_schedules_dimmer_shutoff(make_zone_controller) -> None:
    config = DimmerConfig("light.dimmer", 30)
    controller = make_zone_controller(
        dimmer_off_delay_seconds=12,
        dimmer_configs=[config],
        dimmer_by_entity={config.entity_id: config},
    )
    context = Context()

    asyncio.run(
        controller.apply_zone_level(
            0,
            context=context,
            source_entity_id=config.entity_id,
        )
    )

    controller.entry.async_create_background_task.assert_called_once()
    hass, coroutine, name = controller.entry.async_create_background_task.call_args.args
    assert hass is controller.hass
    assert name == "Test delayed dimmer off"
    coroutine.close()


def test_new_activity_cancels_pending_dimmer_shutoff(make_zone_controller) -> None:
    controller = make_zone_controller()
    pending_task = Mock()
    pending_task.done.return_value = False
    controller._pending_dimmer_off_task = pending_task

    controller._cancel_dimmer_off()

    pending_task.cancel.assert_called_once_with()
    assert controller._pending_dimmer_off_task is None


def test_delayed_shutoff_executes_a_turn_off_plan(make_zone_controller) -> None:
    controller = make_zone_controller(zone_brightness=0)
    context = Context()

    asyncio.run(controller._async_delayed_dimmer_off(context, "light.dimmer"))

    controller.executor.execute_dimmer_plan.assert_called_once_with(
        [DimmerPlanEntry("light.dimmer", None)],
        context=context,
        on_command=controller._record_expected_dimmer_update,
    )


def test_delayed_shutoff_is_ignored_after_zone_is_turned_on(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(zone_brightness=20)

    asyncio.run(controller._async_delayed_dimmer_off(Context(), "light.dimmer"))

    controller.executor.execute_dimmer_plan.assert_not_called()


def test_service_context_is_a_child_of_external_input(make_zone_controller) -> None:
    controller = make_zone_controller()
    parent_context = Context()

    service_context = controller._new_internal_context(parent_context)

    assert service_context.id != parent_context.id
    assert service_context.parent_id == parent_context.id


def test_apply_zone_level_builds_role_plans(make_zone_controller) -> None:
    light = LightConfig("light.mapped", 0, 100, "linear", 0, 100)
    dimmer = DimmerConfig("light.dimmer", 30)
    switch = SwitchConfig("light.switch", 30)
    controller = make_zone_controller(
        light_configs=[light],
        dimmer_configs=[dimmer],
        switch_configs=[switch],
    )
    parent_context = Context()

    asyncio.run(
        controller._async_apply_zone_level(
            50,
            context=parent_context,
            source_entity_id="light.dimmer",
        )
    )

    service_context = controller.executor.execute_light_plan.call_args.kwargs["context"]
    controller.executor.execute_light_plan.assert_called_once_with(
        [LightPlanEntry("light.mapped", 50)],
        context=service_context,
    )
    controller.executor.execute_dimmer_plan.assert_called_once_with(
        [DimmerPlanEntry("light.dimmer", 50)],
        context=service_context,
        on_command=controller._record_expected_dimmer_update,
    )
    controller.executor.execute_switch_plan.assert_called_once_with(
        [SwitchPlanEntry("light.switch", True)],
        context=service_context,
    )
    assert service_context.parent_id == parent_context.id
    assert controller.zone_brightness == 50


def test_only_latest_waiting_zone_request_is_applied(make_zone_controller) -> None:
    async def exercise() -> None:
        controller = make_zone_controller()
        first_started = asyncio.Event()
        release_first = asyncio.Event()
        applied_levels = []

        async def apply_level(pct, *, context, source_entity_id) -> None:
            applied_levels.append(pct)
            controller.zone_brightness = pct
            if pct == 10:
                first_started.set()
                await release_first.wait()

        controller._async_apply_zone_level = apply_level
        context = Context()
        first = asyncio.create_task(
            controller.apply_zone_level(10, context=context, source_entity_id=None)
        )
        await first_started.wait()
        second = asyncio.create_task(
            controller.apply_zone_level(20, context=context, source_entity_id=None)
        )
        latest = asyncio.create_task(
            controller.apply_zone_level(30, context=context, source_entity_id=None)
        )
        await asyncio.sleep(0)

        release_first.set()
        await asyncio.gather(first, second, latest)

        assert applied_levels == [10, 30]
        assert controller.zone_brightness == 30

    asyncio.run(exercise())


def test_zero_level_does_not_sync_source_dimmer(make_zone_controller) -> None:
    dimmer = DimmerConfig("light.dimmer", 30)
    controller = make_zone_controller(
        dimmer_configs=[dimmer],
        light_configs=[],
        switch_configs=[],
    )

    asyncio.run(
        controller._async_apply_zone_level(
            0,
            context=Context(),
            source_entity_id=dimmer.entity_id,
        )
    )

    controller.executor.execute_dimmer_plan.assert_called_once_with(
        [],
        context=controller.executor.execute_dimmer_plan.call_args.kwargs["context"],
        on_command=controller._record_expected_dimmer_update,
    )


def test_delayed_self_update_is_ignored_after_zone_level_changes(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(zone_brightness=60)
    command_context = Context()
    controller._record_expected_dimmer_update(
        DimmerPlanEntry("light.dimmer", 30), command_context
    )

    reason = controller.dimmer_event_ignore_reason(
        "light.dimmer",
        State("light.dimmer", "on", {"brightness": 255}),
        State("light.dimmer", "on", {"brightness": 77}),
        command_context,
    )

    assert reason == "matches pending controller dimmer command"


def test_reused_context_is_not_ignored_after_expected_update_is_consumed(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(zone_brightness=60)
    command_context = Context()
    controller._record_expected_dimmer_update(
        DimmerPlanEntry("light.dimmer", 30), command_context
    )
    old_level = State("light.dimmer", "on", {"brightness": 77})
    expected_update = State("light.dimmer", "on", {"brightness": 77})

    assert (
        controller.dimmer_event_ignore_reason(
            "light.dimmer", old_level, expected_update, command_context
        )
        == "matches pending controller dimmer command"
    )

    # Some devices keep the last command context for later physical updates.
    # Once its matching update has been consumed, a later event with that same
    # context must still be handled, even if it returns to the old target.
    assert (
        controller.dimmer_event_ignore_reason(
            "light.dimmer", old_level, expected_update, command_context
        )
        is None
    )


def test_dimmer_event_at_a_different_level_still_passes_with_old_context(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(zone_brightness=60)
    command_context = Context()
    controller._record_expected_dimmer_update(
        DimmerPlanEntry("light.dimmer", 30), command_context
    )

    reason = controller.dimmer_event_ignore_reason(
        "light.dimmer",
        State("light.dimmer", "on", {"brightness": 77}),
        State("light.dimmer", "on", {"brightness": 128}),
        command_context,
    )

    assert reason is None


def test_on_state_without_brightness_is_not_discarded_as_current_level(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(zone_brightness=30)

    reason = controller.dimmer_event_ignore_reason(
        "light.dimmer",
        State("light.dimmer", "off", {}),
        State("light.dimmer", "on", {}),
        Context(),
    )

    assert reason is None


def test_turning_on_with_a_different_default_is_not_discarded(
    make_zone_controller,
) -> None:
    dimmer = DimmerConfig("light.dimmer", 50)
    controller = make_zone_controller(
        zone_brightness=30,
        dimmer_by_entity={dimmer.entity_id: dimmer},
    )

    reason = controller.dimmer_event_ignore_reason(
        dimmer.entity_id,
        State(dimmer.entity_id, "off", {}),
        State(dimmer.entity_id, "on", {"brightness": 77}),
        Context(),
    )

    assert reason is None


def test_fade_off_applies_acknowledgement_dip_and_schedules_fade(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(
        zone_brightness=60,
        hold_dim_amount=15,
    )
    context = Context()

    asyncio.run(controller.fade_off(context=context, source_entity_id="event.wall"))

    assert controller.zone_brightness == 45
    controller.entry.async_create_background_task.assert_called_once()
    _, coroutine, name = controller.entry.async_create_background_task.call_args.args
    assert name == "Test fade zone off"
    coroutine.close()


def test_fade_off_reaches_zero_over_its_configured_duration(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(zone_brightness=40, fade_off_seconds=2)

    with patch.object(controller_module.asyncio, "sleep", return_value=None):
        asyncio.run(controller._async_fade_off(context=Context()))

    assert controller.zone_brightness == 0


def test_restore_uses_an_on_dimmer_brightness(make_zone_controller) -> None:
    config = DimmerConfig("light.dimmer", 35)
    controller = make_zone_controller(
        dimmer_configs=[config],
        hass=SimpleNamespace(
            states=SimpleNamespace(
                get=lambda entity_id: State(entity_id, "on", {"brightness": 128})
            )
        ),
    )

    controller.restore_applied_level(None)

    assert controller.zone_brightness == pytest.approx(50.2, abs=0.1)


def test_explicit_restored_level_sets_zone_brightness(make_zone_controller) -> None:
    controller = make_zone_controller()

    controller.restore_applied_level(42)

    assert controller.zone_brightness == 42


def test_initial_brightness_uses_an_on_switch_when_no_dimmer_is_on(
    make_zone_controller,
) -> None:
    config = SwitchConfig("light.switch", 35)
    controller = make_zone_controller(
        switch_configs=[config],
        hass=SimpleNamespace(
            states=SimpleNamespace(get=lambda entity_id: State(entity_id, "on", {}))
        ),
    )

    assert controller._initial_zone_brightness() == 100


def test_register_light_entity_publishes_zone_brightness(make_zone_controller) -> None:
    controller = make_zone_controller(zone_brightness=50)
    entity = SimpleNamespace(async_write_ha_state=Mock())

    controller.register_light_entity(entity)

    assert entity._attr_is_on is True
    assert entity._attr_brightness == 128
    assert entity._attr_color_mode is ColorMode.BRIGHTNESS
    entity.async_write_ha_state.assert_called_once_with()

    controller.zone_brightness = 0
    controller._publish_applied_level()

    assert entity._attr_is_on is False
    assert entity._attr_brightness is None
    assert entity._attr_color_mode is None
    assert entity.async_write_ha_state.call_count == 2


def test_default_turn_on_brightness_uses_first_configured_input(
    make_zone_controller,
) -> None:
    controller = make_zone_controller(
        dimmer_configs=[DimmerConfig("light.dimmer", 35)],
        switch_configs=[SwitchConfig("light.switch", 42)],
    )

    assert controller.default_turn_on_brightness == 35
