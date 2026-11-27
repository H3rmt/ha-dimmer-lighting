"""Tests for switch input handling and zone-state synchronization."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import SwitchConfig
from custom_components.dimmer_lighting.roles.switches import (
    SwitchSyncPlan,
    async_handle_switch_change,
    plan_switch_sync,
)


def _switch(entity_id: str, brightness: float = 30) -> SwitchConfig:
    return SwitchConfig(entity_id, entity_id, brightness)


def _state(entity_id: str, state: str) -> State:
    return State(entity_id, state, {})


@pytest.mark.parametrize(
    ("zone_on", "expected"),
    [
        (True, SwitchSyncPlan(turn_on=("switch.off",))),
        (False, SwitchSyncPlan(turn_off=("switch.on",))),
    ],
)
def test_plan_switch_sync_matches_zone_state(
    zone_on: bool, expected: SwitchSyncPlan
) -> None:
    """Switch plans mirror zone on/off and skip unavailable entities."""
    plan = plan_switch_sync(
        [
            _switch("switch.on"),
            _switch("switch.off"),
            _switch("switch.unavailable"),
            _switch("switch.missing"),
        ],
        {
            "switch.on": _state("switch.on", "on"),
            "switch.off": _state("switch.off", "off"),
            "switch.unavailable": _state("switch.unavailable", "unavailable"),
        },
        zone_on=zone_on,
    )

    assert plan == expected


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
    config = _switch("switch.wall", 42)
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

    zone.async_apply_zone_level.assert_awaited_once_with(
        pct=expected_pct,
        only_brighten=only_brighten,
        context=context,
    )


def test_switch_attribute_change_does_not_reapply_level() -> None:
    """Only an on/off transition, not an attribute update, controls the zone."""
    context = Context()
    config = _switch("switch.wall")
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
