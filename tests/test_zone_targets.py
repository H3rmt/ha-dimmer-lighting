"""Tests for immediate zone application and cancellable software fades."""

import asyncio
from unittest.mock import AsyncMock, patch

from homeassistant.core import Context

from custom_components.dimmer_lighting.zone import controller as controller_module


def test_zone_level_change_applies_immediately(make_zone_controller) -> None:
    controller = make_zone_controller()

    asyncio.run(
        controller.apply_zone_level(
            80,
            context=Context(),
            source_entity_id=None,
        )
    )

    assert controller.zone_brightness == 80
    controller.executor.execute_light_plan.assert_called_once()
    controller.executor.execute_dimmer_plan.assert_called_once_with(
        [],
        context=controller.executor.execute_dimmer_plan.call_args.kwargs["context"],
        on_command=controller._block_dimmer_input_after_command,
    )


def test_fade_off_dips_then_fades_to_zero(make_zone_controller) -> None:
    async def exercise() -> None:
        controller = make_zone_controller(zone_brightness=60, fade_off_seconds=2)
        controller.entry.async_create_background_task = lambda hass, coroutine, name: (
            asyncio.create_task(coroutine)
        )

        with patch.object(
            controller_module.asyncio, "sleep", new_callable=AsyncMock
        ) as sleep:
            await controller.fade_off(context=Context(), source_entity_id="event.wall")
            task = controller._pending_fade_off_task
            assert task is not None
            await task

        assert controller.zone_brightness == 0
        assert [call.args[0] for call in sleep.await_args_list] == [
            0.5,
            0.5,
            0.5,
            0.5,
            1.5,
        ]

    asyncio.run(exercise())


def test_fade_stops_if_zone_brightness_changes_externally(
    make_zone_controller,
) -> None:
    async def exercise() -> None:
        controller = make_zone_controller(zone_brightness=45, fade_off_seconds=2)

        async def external_change(_delay: float) -> None:
            controller.zone_brightness = 70

        with patch.object(
            controller_module.asyncio,
            "sleep",
            new_callable=AsyncMock,
            side_effect=external_change,
        ):
            await controller._async_fade_off(context=Context())

        assert controller.zone_brightness == 70

    asyncio.run(exercise())
