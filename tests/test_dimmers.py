"""Tests for dimmer input interpretation and synchronization planning."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import DimmerConfig
from custom_components.dimmer_lighting.roles.dimmers import (
    DimmerPlanEntry,
    handle_dimmer_change,
    plan_dimmer_sync,
)


def _config(entity_id: str, turn_on_brightness: float = 20) -> DimmerConfig:
    return DimmerConfig(entity_id=entity_id, turn_on_brightness=turn_on_brightness)


def _state(entity_id: str, state: str, brightness: float | None = None) -> State:
    attributes = (
        {"brightness": round(brightness * 255 / 100)} if brightness is not None else {}
    )
    return State(entity_id, state, attributes)


@pytest.mark.parametrize(
    (
        "old_state",
        "new_state",
        "new_brightness",
        "turn_on_brightness",
        "expected_pct",
    ),
    [
        ("off", "on", None, 30, 30),
        (None, "on", None, 35, 35),
        ("on", "on", 55, 30, 54.9),
        ("on", "on", None, 30, 30),
        ("on", "off", None, 30, 0),
    ],
)
def test_dimmer_change_applies_its_interpreted_level(
    old_state: str | None,
    new_state: str,
    new_brightness: float | None,
    turn_on_brightness: float,
    expected_pct: float,
) -> None:
    config = _config("light.dimmer", turn_on_brightness)
    context = Context()
    zone = SimpleNamespace(
        dimmer_by_entity={config.entity_id: config},
        zone_name="Test",
        debug_enabled=False,
        apply_zone_level=AsyncMock(),
    )
    previous = _state(config.entity_id, old_state) if old_state is not None else None

    asyncio.run(
        handle_dimmer_change(
            zone,
            config.entity_id,
            previous,
            _state(config.entity_id, new_state, new_brightness),
            context,
        )
    )

    call = zone.apply_zone_level.await_args.kwargs
    assert call["pct"] == pytest.approx(expected_pct, abs=0.1)
    assert call["context"] is context
    assert call["source_entity_id"] == config.entity_id


def test_positive_sync_plan_includes_source_dimmer() -> None:
    configs = [_config("light.a"), _config("light.b")]

    assert plan_dimmer_sync(20, configs, source_entity_id="light.a") == [
        DimmerPlanEntry("light.a", 20),
        DimmerPlanEntry("light.b", 20),
    ]


def test_sync_plan_targets_all_dimmers_when_there_is_no_source() -> None:
    configs = [_config("light.a"), _config("light.b")]

    assert plan_dimmer_sync(20, configs) == [
        DimmerPlanEntry("light.a", 20),
        DimmerPlanEntry("light.b", 20),
    ]


def test_zero_sync_plan_skips_source_dimmer() -> None:
    configs = [_config("light.source"), _config("light.other")]

    assert plan_dimmer_sync(0, configs, source_entity_id="light.source") == [
        DimmerPlanEntry("light.other", 0),
    ]
