"""Tests for switch input handling and zone-state synchronization."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import SwitchConfig
from custom_components.dimmer_lighting.roles.switches import (
    SwitchPlanEntry,
    handle_switch_change,
    plan_switch_sync,
)


def _switch(entity_id: str, brightness: float = 30) -> SwitchConfig:
    return SwitchConfig(entity_id, brightness)


@pytest.mark.parametrize("zone_on", [True, False])
def test_switch_plan_mirrors_zone_on_state(zone_on: bool) -> None:
    configs = [_switch("light.a"), _switch("light.b")]
    expected = [SwitchPlanEntry(config.entity_id, zone_on) for config in configs]

    assert plan_switch_sync(zone_on, configs) == expected


@pytest.mark.parametrize(
    ("new_state", "expected_pct"),
    [
        ("on", 42),
        ("off", 0),
    ],
)
def test_switch_transition_applies_zone_level(
    new_state: str, expected_pct: float
) -> None:
    context = Context()
    config = _switch("light.wall", 42)
    zone = SimpleNamespace(
        switch_by_entity={config.entity_id: config},
        zone_name="Test",
        debug_enabled=False,
        apply_zone_level=AsyncMock(),
    )

    asyncio.run(
        handle_switch_change(
            zone,
            config.entity_id,
            State(config.entity_id, new_state, {}),
            context,
        )
    )

    zone.apply_zone_level.assert_awaited_once_with(
        pct=expected_pct,
        context=context,
        source_entity_id=config.entity_id,
    )
