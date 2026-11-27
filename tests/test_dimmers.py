"""Tests for dimmer level interpretation and synchronization planning."""

import pytest
from homeassistant.core import State

from custom_components.dimmer_lighting.config import DimmerConfig
from custom_components.dimmer_lighting.roles.dimmers import (
    dimmer_level_pct,
    plan_dimmer_sync,
    previous_level_pct,
)


def _config(entity_id: str, turn_on_brightness: float = 20) -> DimmerConfig:
    return DimmerConfig(
        entity_id=entity_id, name=entity_id, turn_on_brightness=turn_on_brightness
    )


def _state(state: str, brightness: float | None = None) -> State:
    attributes = {"brightness": round(brightness * 255 / 100)} if brightness else {}
    return State("light.test", state, attributes)


def test_level_uses_reported_brightness() -> None:
    """A dimmer's level comes from its brightness attribute."""
    assert dimmer_level_pct(_config("light.a"), _state("on", 55)) == pytest.approx(
        55, abs=0.5
    )


def test_level_falls_back_to_configured_turn_on_brightness() -> None:
    """An on-state without a brightness attribute uses the dimmer's fallback."""
    assert dimmer_level_pct(_config("light.a", 35), _state("on")) == 35


def test_previous_level_is_zero_when_the_dimmer_was_not_on() -> None:
    """A dimmer that was off or unavailable has no prior level."""
    assert previous_level_pct(_config("light.a"), None) == 0
    assert previous_level_pct(_config("light.a"), _state("off")) == 0


def test_previous_level_uses_brightness_or_fallback() -> None:
    """A previously-on dimmer reports its level with the same fallback rule."""
    assert previous_level_pct(_config("light.a"), _state("on", 60)) == pytest.approx(60)
    assert previous_level_pct(_config("light.a", 25), _state("on")) == 25


def test_sync_off_turns_only_on_dimmers_off() -> None:
    """An off target turns off the dimmers that are on."""
    plan = plan_dimmer_sync(
        [_config("light.a"), _config("light.b"), _config("light.c")],
        {
            "light.a": _state("on", 40),
            "light.b": _state("off"),
            "light.c": None,
        },
        None,
    )

    assert plan.turn_off == ("light.a",)
    assert plan.turn_on == ()
    assert plan.turn_on_pct is None


def test_sync_on_commands_dimmers_not_at_the_target() -> None:
    """Dimmers at the target stay untouched; others turn on at the target."""
    plan = plan_dimmer_sync(
        [_config("light.a"), _config("light.b"), _config("light.c")],
        {
            "light.a": _state("on", 40),
            "light.b": _state("on", 20),
            "light.c": _state("off"),
        },
        20,
    )

    assert plan.turn_on == ("light.a", "light.c")
    assert plan.turn_on_pct == 20
    assert plan.turn_off == ()


def test_sync_ignores_unavailable_dimmers() -> None:
    """Unavailable dimmers are not commanded."""
    plan = plan_dimmer_sync(
        [_config("light.a")],
        {"light.a": _state("unavailable")},
        50,
    )

    assert plan.turn_on == ()
