"""Tests for coalesced zone targets and software-fade cancellation."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import DimmerConfig
from custom_components.dimmer_lighting.zone.controller import ZoneController


def _controller(make_zone_controller, **overrides) -> ZoneController:
    """Create a controller shell with a real target worker for fade tests."""
    defaults = {
        "entry": SimpleNamespace(
            async_create_background_task=lambda hass, coro, name: asyncio.create_task(
                coro
            )
        ),
        "fade_off_seconds": 0.01,
        "dimmer_off_delay_seconds": 0,
        "dimmer_entities": [],
        "_async_apply_zone_level_once": AsyncMock(),
        "_publish_applied_level": Mock(),
    }
    return make_zone_controller(**(defaults | overrides))


def test_pending_targets_coalesce_to_the_latest_level(make_zone_controller) -> None:
    """A burst arriving before worker execution applies only its last target."""

    async def exercise() -> None:
        controller = _controller(make_zone_controller)
        context = Context()
        await controller.async_apply_zone_level(pct=3, context=context, transition=0.01)
        await controller.async_apply_zone_level(pct=9, context=context, transition=0.01)
        await controller.async_apply_zone_level(
            pct=30, context=context, transition=0.01
        )
        await asyncio.sleep(0.05)

        controller._async_apply_zone_level_once.assert_awaited_once()
        assert controller._async_apply_zone_level_once.await_args.kwargs["pct"] == 30
        assert controller.applied_pct == 30

    asyncio.run(exercise())


def test_external_activity_invalidates_a_pending_fade(make_zone_controller) -> None:
    """A newer input invalidates the pending fade target before it runs."""

    async def exercise() -> None:
        controller = _controller(make_zone_controller)
        controller.is_internal_context = Mock(return_value=False)
        context = Context()
        await controller.async_apply_zone_level(
            pct=80, context=context, transition=0.01
        )
        controller.note_external_activity(Context())
        await asyncio.sleep(0)

        controller._async_apply_zone_level_once.assert_not_awaited()
        assert controller._pending_target is None

    asyncio.run(exercise())


def test_external_activity_cancels_a_fade_after_its_first_frame(
    make_zone_controller,
) -> None:
    """A fade stops progressing when new activity arrives mid-transition."""

    async def exercise() -> None:
        controller = _controller(make_zone_controller)
        controller.is_internal_context = Mock(return_value=False)
        first_frame_applied = asyncio.Event()

        async def apply_frame(**kwargs) -> None:
            first_frame_applied.set()

        controller._async_apply_zone_level_once.side_effect = apply_frame
        context = Context()
        await controller.async_apply_zone_level(
            pct=100,
            context=context,
            transition=10,
        )
        await asyncio.wait_for(first_frame_applied.wait(), timeout=1)

        controller.note_external_activity(Context())
        await asyncio.sleep(0.05)

        controller._async_apply_zone_level_once.assert_awaited_once()
        controller.shutdown()

    asyncio.run(exercise())


def test_normal_zone_level_change_is_immediate(make_zone_controller) -> None:
    """A normal request applies immediately without requesting a software fade."""

    async def exercise() -> None:
        controller = _controller(make_zone_controller)
        context = Context()

        await controller.async_apply_zone_level(pct=80, context=context)

        controller._async_apply_zone_level_once.assert_awaited_once()
        assert controller._async_apply_zone_level_once.await_args.kwargs["pct"] == 80
        assert controller._pending_target is None

    asyncio.run(exercise())


def test_fade_frames_are_limited_to_one_per_second(make_zone_controller) -> None:
    """A fade starts immediately and issues at most one frame per second."""

    async def exercise() -> None:
        controller = _controller(make_zone_controller)
        context = Context()

        await controller.async_apply_zone_level(
            pct=100,
            context=context,
            transition=10,
        )
        await asyncio.sleep(0.05)
        controller._async_apply_zone_level_once.assert_awaited_once()
        frame_pct = controller._async_apply_zone_level_once.await_args.kwargs["pct"]
        assert frame_pct == pytest.approx(1)

        await asyncio.sleep(0.6)
        controller._async_apply_zone_level_once.assert_awaited_once()

    asyncio.run(exercise())


def test_fade_off_accelerates_with_a_quadratic_curve(make_zone_controller) -> None:
    """Equal time intervals remove less brightness early and more near the end."""

    async def exercise() -> list[float]:
        controller = _controller(make_zone_controller)
        controller.applied_pct = 100
        levels: list[float] = []
        frames_applied = asyncio.Event()

        async def record_frame(**kwargs) -> None:
            levels.append(kwargs["pct"])
            if len(levels) == 10:
                frames_applied.set()

        async def skip_frame_delay(awaitable, timeout: float) -> None:
            awaitable.close()
            raise TimeoutError

        controller._async_apply_zone_level_once.side_effect = record_frame
        with patch.object(asyncio, "wait_for", skip_frame_delay):
            await controller.async_apply_zone_level(
                pct=0,
                context=Context(),
                transition=10,
            )
            await frames_applied.wait()
            controller.shutdown()

        return levels

    assert asyncio.run(exercise()) == pytest.approx(
        [99, 96, 91, 84, 75, 64, 51, 36, 19, 0]
    )


def test_fade_off_continues_when_dimmer_returns_to_last_observed_level(
    make_zone_controller,
) -> None:
    """A temporary dimmer change does not cancel fade-off if reverted by its check."""

    async def exercise() -> None:
        state = State("light.dimmer", "on", {"brightness": 115})  # 45%
        controller = _controller(
            make_zone_controller,
            dimmer_configs=[DimmerConfig("light.dimmer", 45)],
            hass=SimpleNamespace(states=SimpleNamespace(get=lambda _entity: state)),
        )
        controller.applied_pct = 45
        controller._async_apply_zone_level_once = AsyncMock()
        context = Context()

        await controller.async_apply_zone_level(pct=0, context=context, transition=0.01)
        await asyncio.sleep(0)
        controller.defer_dimmer_change(
            "light.dimmer",
            state,
            State("light.dimmer", "on", {"brightness": 200}),
            context,
        )
        state = State("light.dimmer", "on", {"brightness": 115})
        await asyncio.sleep(0.03)

        controller._async_apply_zone_level_once.assert_awaited_once()
        assert controller.applied_pct == 0

    asyncio.run(exercise())


def test_fade_off_applies_external_dimmer_change_after_detecting_it(
    make_zone_controller,
) -> None:
    """A dimmer left at a new level is handled when the fade checks its state."""

    async def exercise() -> None:
        state = State("light.dimmer", "on", {"brightness": 115})  # 45%
        controller = _controller(
            make_zone_controller,
            dimmer_configs=[DimmerConfig("light.dimmer", 45)],
            hass=SimpleNamespace(states=SimpleNamespace(get=lambda _entity: state)),
        )
        controller.applied_pct = 45
        context = Context()
        await controller.async_apply_zone_level(pct=0, context=context, transition=0.01)
        await asyncio.sleep(0)
        controller.defer_dimmer_change(
            "light.dimmer",
            state,
            State("light.dimmer", "on", {"brightness": 200}),
            context,
        )
        state = State("light.dimmer", "on", {"brightness": 200})

        with patch(
            "custom_components.dimmer_lighting.zone.controller.async_handle_dimmer_change",
            new_callable=AsyncMock,
        ) as handle_change:
            await asyncio.sleep(0.03)

        handle_change.assert_awaited_once_with(
            controller,
            "light.dimmer",
            State("light.dimmer", "on", {"brightness": 115}),
            state,
            context,
        )
        controller._async_apply_zone_level_once.assert_not_awaited()

    asyncio.run(exercise())


def test_shortest_fade_still_spans_its_duration(make_zone_controller) -> None:
    """A one-second fade keeps a start/end pair instead of turning off at once."""

    async def exercise() -> None:
        controller = _controller(make_zone_controller)
        controller.applied_pct = 100
        context = Context()

        await controller.async_apply_zone_level(
            pct=0,
            context=context,
            transition=1,
        )
        await asyncio.sleep(0.05)

        # The lone fade frame is deferred, so nothing applies yet.
        controller._async_apply_zone_level_once.assert_not_awaited()
        assert controller.applied_pct == 100

        await asyncio.sleep(1.1)
        controller._async_apply_zone_level_once.assert_awaited_once()
        assert controller._async_apply_zone_level_once.await_args.kwargs["pct"] == 0
        assert controller.applied_pct == 0

    asyncio.run(exercise())
