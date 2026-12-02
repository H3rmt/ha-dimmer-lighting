"""Tests for the zone light entity."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.core import State

from custom_components.dimmer_lighting.light import ZoneLight


def _entity(controller: SimpleNamespace) -> ZoneLight:
    """Build the entity against a mocked controller and entry."""
    return ZoneLight(SimpleNamespace(entry_id="entry", title="Zone"), controller)


def _controller(**overrides) -> SimpleNamespace:
    """Create the controller methods and values needed by the light entity."""
    controller = SimpleNamespace(
        applied_pct=42.0,
        target_pct=0.0,
        default_turn_on_brightness=35.0,
        register_light_entity=Mock(),
        restore_applied_level=Mock(),
        async_apply_zone_level=AsyncMock(),
    )
    for name, value in overrides.items():
        setattr(controller, name, value)
    return controller


def test_restored_on_state_seeds_the_controller_before_registering() -> None:
    """The entity restores its brightness, then registers with the controller."""
    controller = _controller()
    entity = _entity(controller)
    last_state = State("light.zone", "on", {"brightness": 127})

    with (
        patch(
            "homeassistant.helpers.restore_state.RestoreEntity.async_get_last_state",
            AsyncMock(return_value=last_state),
        ),
        patch("homeassistant.helpers.entity.Entity.async_added_to_hass", AsyncMock()),
    ):
        asyncio.run(entity.async_added_to_hass())

    controller.restore_applied_level.assert_called_once_with(
        pytest.approx(49.8, abs=0.1)
    )
    controller.register_light_entity.assert_called_once_with(entity)


def test_restored_off_state_seeds_zero() -> None:
    """A restored off light seeds a zero zone level."""
    controller = _controller()
    entity = _entity(controller)

    with (
        patch(
            "homeassistant.helpers.restore_state.RestoreEntity.async_get_last_state",
            AsyncMock(return_value=State("light.zone", "off", {})),
        ),
        patch("homeassistant.helpers.entity.Entity.async_added_to_hass", AsyncMock()),
    ):
        asyncio.run(entity.async_added_to_hass())

    controller.restore_applied_level.assert_called_once_with(0)
    controller.register_light_entity.assert_called_once_with(entity)


def test_turn_on_uses_requested_brightness_and_transition() -> None:
    """Brightness and transition service data are forwarded as a zone request."""
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on(brightness=127, transition=2.5))

    call = controller.async_apply_zone_level.await_args.kwargs
    assert call["pct"] == pytest.approx(49.8, abs=0.1)
    assert call["only_brighten"] is False
    assert call["transition"] == 2.5
    assert call["context"] is not None


def test_turn_on_accepts_percentage_brightness() -> None:
    """A direct percentage brightness request maps to the zone percentage."""
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on(brightness_pct=55))

    assert controller.async_apply_zone_level.await_args.kwargs["pct"] == 55


def test_zero_brightness_turn_on_request_sets_zone_off() -> None:
    """A zero brightness value remains zero instead of rounding up to 1%."""
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on(brightness=0))

    assert controller.async_apply_zone_level.await_args.kwargs["pct"] == 0


def test_turn_on_without_brightness_uses_configured_level_from_off() -> None:
    """Turning on without a brightness uses the configured zone fallback."""
    controller = _controller(target_pct=0.0, default_turn_on_brightness=35.0)
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on())

    assert controller.async_apply_zone_level.await_args.kwargs["pct"] == 35.0


def test_turn_on_without_brightness_keeps_current_level() -> None:
    """Turning on an active zone without brightness keeps its current target."""
    controller = _controller(target_pct=62.0)
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on())

    assert controller.async_apply_zone_level.await_args.kwargs["pct"] == 62.0


def test_turn_off_forwards_transition() -> None:
    """A normal light transition fades the zone to zero."""
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_off(transition=4))

    call = controller.async_apply_zone_level.await_args.kwargs
    assert call["pct"] == 0
    assert call["only_brighten"] is False
    assert call["transition"] == 4
