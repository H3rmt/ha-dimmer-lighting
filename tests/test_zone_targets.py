"""Tests for coalesced zone targets and software-fade cancellation."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from homeassistant.core import Context

from custom_components.dimmer_lighting.zone.controller import ZoneController


def _controller() -> ZoneController:
    """Create a minimal controller shell for target-worker tests."""
    controller = object.__new__(ZoneController)
    controller.hass = object()
    controller.entry = SimpleNamespace(
        async_create_background_task=lambda hass, coro, name: asyncio.create_task(coro)
    )
    controller.zone_name = "Test"
    controller.transition_duration_seconds = 0.01
    controller.dimmer_off_delay_seconds = 0
    controller.dimmer_entities = []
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
    controller.cancel_pending_dimmer_off = Mock()
    controller.cancel_pending_off = Mock()
    controller._async_apply_zone_level_once = AsyncMock()
    controller._publish_applied_level = Mock()
    return controller


def test_pending_targets_coalesce_to_the_latest_level() -> None:
    """A burst arriving before worker execution applies only its last target."""

    async def exercise() -> None:
        controller = _controller()
        context = Context()
        await controller.async_apply_zone_level(
            pct=3, only_brighten=False, context=context
        )
        await controller.async_apply_zone_level(
            pct=9, only_brighten=False, context=context
        )
        await controller.async_apply_zone_level(
            pct=30, only_brighten=False, context=context
        )
        await asyncio.sleep(0.05)

        controller._async_apply_zone_level_once.assert_awaited_once()
        assert controller._async_apply_zone_level_once.await_args.kwargs["pct"] == 30
        assert controller.applied_pct == 30

    asyncio.run(exercise())


def test_external_activity_invalidates_a_pending_fade() -> None:
    """A newer input invalidates the pending fade target before it runs."""

    async def exercise() -> None:
        controller = _controller()
        controller.is_internal_context = Mock(return_value=False)
        context = Context()
        await controller.async_apply_zone_level(
            pct=80, only_brighten=False, context=context
        )
        controller.note_external_activity(Context())
        await asyncio.sleep(0)

        controller._async_apply_zone_level_once.assert_not_awaited()
        assert controller._pending_target is None

    asyncio.run(exercise())
