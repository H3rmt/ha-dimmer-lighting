"""Tests for switch input handling and zone-state synchronization."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import SwitchConfig
from custom_components.dimmer_lighting.roles.switches import (
    async_handle_switch_change,
    plan_switch_sync,
)


def _switch(entity_id: str, brightness: float = 30) -> SwitchConfig:
    return SwitchConfig(entity_id, entity_id, brightness)


def _state(entity_id: str, state: str) -> State:
    return State(entity_id, state, {})


@pytest.mark.parametrize(
    ("zone_on", "expected_on", "expected_off"),
    [
        (True, ("light.off",), ()),
        (False, (), ("light.on",)),
    ],
)
def test_plan_switch_sync_matches_zone_state(
    zone_on: bool, expected_on: tuple[str, ...], expected_off: tuple[str, ...]
) -> None:
    """Switch plans mirror zone on/off and skip unavailable entities."""
    plan = plan_switch_sync(
        [
            _switch("light.on"),
            _switch("light.off"),
            _switch("light.unavailable"),
            _switch("light.missing"),
        ],
        {
            "light.on": _state("light.on", "on"),
            "light.off": _state("light.off", "off"),
            "light.unavailable": _state("light.unavailable", "unavailable"),
        },
        zone_on=zone_on,
    )

    assert tuple(config.entity_id for config in plan.turn_on) == expected_on
    assert tuple(config.entity_id for config in plan.turn_off) == expected_off


@pytest.mark.parametrize(
    ("new_state", "expected_pct", "only_brighten"),
    [
        ("on", 42, True),
        ("off", 0, False),
    ],
)
def test_switch_transition_applies_zone_level(
    new_state: str, expected_pct: float, only_brighten: bool
) -> None:
    """Turning the switch on sets its level; turning it off sets zone zero."""
    context = Context()
    config = _switch("light.wall", 42)
    zone = SimpleNamespace(
        lock=asyncio.Lock(),
        is_internal_context=Mock(return_value=False),
        cancel_pending_off=Mock(),
        switch_by_entity={config.entity_id: config},
        zone_name="Test",
        debug_enabled=False,
        async_apply_zone_level=AsyncMock(),
    )
    old_state = _state(config.entity_id, "off" if new_state == "on" else "on")

    asyncio.run(
        async_handle_switch_change(
            zone,
            config.entity_id,
            old_state,
            _state(config.entity_id, new_state),
            context,
        )
    )

    call_kwargs = {
        "pct": expected_pct,
        "only_brighten": only_brighten,
        "context": context,
        "source_entity_id": config.entity_id,
    }
    if new_state == "on":
        call_kwargs["force_switch_on_entity_id"] = config.entity_id
    zone.async_apply_zone_level.assert_awaited_once_with(**call_kwargs)


def test_switch_attribute_change_does_not_reapply_level() -> None:
    """Only an on/off transition, not an attribute update, controls the zone."""
    context = Context()
    config = _switch("light.wall")
    zone = SimpleNamespace(
        lock=asyncio.Lock(),
        is_internal_context=Mock(return_value=False),
        cancel_pending_off=Mock(),
        switch_by_entity={config.entity_id: config},
        zone_name="Test",
        debug_enabled=False,
        async_apply_zone_level=AsyncMock(),
    )
    on_state = _state(config.entity_id, "on")

    asyncio.run(
        async_handle_switch_change(zone, config.entity_id, on_state, on_state, context)
    )

    zone.cancel_pending_off.assert_not_called()
    zone.async_apply_zone_level.assert_not_awaited()


def test_light_entity_switch_forces_its_configured_activation_brightness() -> None:
    """A light-backed switch explicitly applies its configured turn-on level."""
    context = Context()
    config = _switch("light.wohnzimmer_switch_4_light_2", 42)
    zone = SimpleNamespace(
        lock=asyncio.Lock(),
        is_internal_context=Mock(return_value=False),
        cancel_pending_off=Mock(),
        switch_by_entity={config.entity_id: config},
        zone_name="Test",
        debug_enabled=False,
        async_apply_zone_level=AsyncMock(),
    )

    asyncio.run(
        async_handle_switch_change(
            zone,
            config.entity_id,
            _state(config.entity_id, "off"),
            _state(config.entity_id, "on"),
            context,
        )
    )

    zone.async_apply_zone_level.assert_awaited_once_with(
        pct=42,
        only_brighten=True,
        context=context,
        force_switch_on_entity_id=config.entity_id,
        source_entity_id=config.entity_id,
    )
