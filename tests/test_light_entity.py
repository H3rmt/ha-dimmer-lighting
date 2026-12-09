"""Tests for the zone light entity."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.core import State

from custom_components.dimmer_lighting.light import ZoneLight


def _entity(controller: SimpleNamespace) -> ZoneLight:
    return ZoneLight(SimpleNamespace(entry_id="entry", title="Zone"), controller)


def _controller(**overrides) -> SimpleNamespace:
    controller = SimpleNamespace(
        zone_brightness=42.0,
        default_turn_on_brightness=35.0,
        register_light_entity=Mock(),
        restore_applied_level=Mock(),
        apply_zone_level=AsyncMock(),
    )
    for name, value in overrides.items():
        setattr(controller, name, value)
    return controller


def test_restored_on_state_seeds_controller_before_registering() -> None:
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


def test_turn_on_converts_brightness_to_zone_percentage() -> None:
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on(brightness=127, transition=2.5))

    call = controller.apply_zone_level.await_args.kwargs
    assert call["pct"] == pytest.approx(49.8, abs=0.1)
    assert call["context"] is not None
    assert call["source_entity_id"] == entity.entity_id


def test_turn_on_accepts_percentage_brightness() -> None:
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on(brightness_pct=55))

    assert controller.apply_zone_level.await_args.kwargs["pct"] == 55


def test_zero_brightness_turn_on_request_sets_zone_off() -> None:
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on(brightness=0))

    assert controller.apply_zone_level.await_args.kwargs["pct"] == 0


def test_turn_on_without_brightness_uses_configured_default() -> None:
    controller = _controller(default_turn_on_brightness=35.0)
    entity = _entity(controller)

    asyncio.run(entity.async_turn_on())

    assert controller.apply_zone_level.await_args.kwargs["pct"] == 35.0


def test_turn_off_sets_zone_to_zero_and_ignores_transition_argument() -> None:
    controller = _controller()
    entity = _entity(controller)

    asyncio.run(entity.async_turn_off(transition=4))

    call = controller.apply_zone_level.await_args
    assert call.args == (0.0,)
    assert call.kwargs["context"] is not None
    assert call.kwargs["source_entity_id"] == entity.entity_id
