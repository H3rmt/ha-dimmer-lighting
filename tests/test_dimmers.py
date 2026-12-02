"""Tests for dimmer level interpretation and synchronization planning."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from homeassistant.core import Context, State

from custom_components.dimmer_lighting.config import DimmerConfig
from custom_components.dimmer_lighting.roles.dimmers import (
    dimmer_level_pct,
    plan_dimmer_sync,
    previous_level_pct,
    async_handle_dimmer_change,
)


def _config(entity_id: str, turn_on_brightness: float = 20) -> DimmerConfig:
    return DimmerConfig(entity_id=entity_id, turn_on_brightness=turn_on_brightness)


def _state(entity_id: str, state: str, brightness: float | None = None) -> State:
    attributes = (
        {"brightness": round(brightness * 255 / 100)} if brightness is not None else {}
    )
    return State(entity_id, state, attributes)


def test_dimmer_level_uses_reported_brightness_or_configured_fallback() -> None:
    """An on dimmer uses its brightness attribute, falling back when absent."""
    assert dimmer_level_pct(_config("light.a"), _state("light.a", "on", 55)) == (
        pytest.approx(55, abs=0.5)
    )
    assert dimmer_level_pct(_config("light.a", 35), _state("light.a", "on")) == 35


def test_previous_level_is_zero_unless_dimmer_was_on() -> None:
    """Previous-level decisions use the on level or zero for inactive states."""
    config = _config("light.a", 25)
    assert previous_level_pct(config, None) == 0
    assert previous_level_pct(config, _state("light.a", "off")) == 0
    assert previous_level_pct(config, _state("light.a", "on", 60)) == pytest.approx(60)
    assert previous_level_pct(config, _state("light.a", "on")) == 25


def test_sync_zero_turns_dimmers_on_at_zero_percent() -> None:
    """A zero target turns on available dimmers that are off or nonzero."""
    plan = plan_dimmer_sync(
        [_config("light.a"), _config("light.b"), _config("light.c")],
        {
            "light.a": _state("light.a", "on", 40),
            "light.b": _state("light.b", "off"),
            "light.c": None,
        },
        0,
    )

    assert plan.turn_on == ("light.a", "light.b")
    assert plan.turn_on_pct == 0


def test_external_dimmer_off_applies_zero_level() -> None:
    """Turning a dimmer off by hand makes the zone target zero, not off."""
    config = _config("light.a")
    context = Context()
    zone = SimpleNamespace(
        lock=asyncio.Lock(),
        is_internal_context=Mock(return_value=False),
        dimmer_by_entity={"light.a": config},
        zone_name="Test",
        debug_enabled=False,
        async_apply_zone_level=AsyncMock(),
    )

    asyncio.run(
        async_handle_dimmer_change(
            zone,
            "light.a",
            _state("light.a", "on", 40),
            _state("light.a", "off"),
            context,
        )
    )

    zone.async_apply_zone_level.assert_awaited_once_with(
        pct=0.0,
        only_brighten=False,
        context=context,
        source_entity_id="light.a",
    )


@pytest.mark.parametrize(
    (
        "old_state_name",
        "old_brightness",
        "new_brightness",
        "turn_on_brightness",
        "expected_pct",
        "only_brighten",
    ),
    [
        ("off", 65, 80, 30, 30, True),
        ("on", 40, 55, 30, 54.9, True),
        ("on", 70, 55, 30, 54.9, False),
        (None, None, 60, 30, 30, True),
        ("off", None, 93.7, 25, 25, True),
        ("on", 0, None, 30, 30, True),
    ],
)
def test_dimmer_turn_on_uses_configured_brightness(
    old_state_name: str | None,
    old_brightness: float | None,
    new_brightness: float | None,
    turn_on_brightness: float,
    expected_pct: float,
    only_brighten: bool,
) -> None:
    """Turning on from off or zero uses config; other moves use reported level."""
    config = _config("light.a", turn_on_brightness=turn_on_brightness)
    context = Context()
    zone = SimpleNamespace(
        lock=asyncio.Lock(),
        is_internal_context=Mock(return_value=False),
        cancel_pending_off=Mock(),
        dimmer_by_entity={"light.a": config},
        zone_name="Test",
        debug_enabled=False,
        async_apply_zone_level=AsyncMock(),
    )
    old_state = (
        _state("light.a", old_state_name, old_brightness)
        if old_state_name is not None
        else None
    )

    asyncio.run(
        async_handle_dimmer_change(
            zone,
            "light.a",
            old_state,
            _state("light.a", "on", new_brightness),
            context,
        )
    )

    zone.async_apply_zone_level.assert_awaited_once()
    call = zone.async_apply_zone_level.await_args.kwargs
    assert call["pct"] == pytest.approx(expected_pct, abs=0.1)
    assert call["only_brighten"] is only_brighten
    assert call["context"] is context


def test_sync_on_targets_changed_dimmers_and_ignores_unavailable() -> None:
    """Only dimmers not already at target receive the synchronized level."""
    plan = plan_dimmer_sync(
        [
            _config("light.match"),
            _config("light.change"),
            _config("light.off"),
            _config("light.missing"),
            _config("light.unavailable"),
        ],
        {
            "light.match": _state("light.match", "on", 20),
            "light.change": _state("light.change", "on", 40),
            "light.off": _state("light.off", "off"),
            "light.unavailable": _state("light.unavailable", "unavailable"),
        },
        20,
    )

    assert plan.turn_on == ("light.change", "light.off")
    assert plan.turn_on_pct == 20
