"""Tests for per-light decisions and command planning."""

import pytest
from homeassistant.core import State

from custom_components.dimmer_lighting.config import LightConfig
from custom_components.dimmer_lighting.roles.lights import (
    LightAction,
    LightPlanEntry,
    decide_light_action,
    plan_light_actions,
)


@pytest.mark.parametrize(
    ("state_on", "current_pct", "target_pct", "only_brighten", "expected"),
    [
        (True, 80, 30, True, LightAction.SKIP),
        (True, 30, 30, True, LightAction.SKIP),
        (True, 30, 30.4, True, LightAction.SKIP),
        (True, 30, 31.1, True, LightAction.SET_BRIGHTNESS),
        (True, 30, 30.4, False, LightAction.SKIP),
        (True, 80, 30, False, LightAction.SET_BRIGHTNESS),
        (False, None, 50, True, LightAction.TURN_ON),
        (False, None, 50, False, LightAction.TURN_ON),
        (True, None, 50, True, LightAction.TURN_ON),
        (True, 40, None, True, LightAction.SKIP),
        (True, 40, None, False, LightAction.TURN_OFF),
        (False, None, None, False, LightAction.SKIP),
    ],
)
def test_decide_light_action(
    state_on: bool,
    current_pct: float | None,
    target_pct: float | None,
    only_brighten: bool,
    expected: LightAction,
) -> None:
    """Light actions respect on-state, tolerance, and increase-only policy."""
    assert (
        decide_light_action(
            state_on=state_on,
            current_pct=current_pct,
            target_pct=target_pct,
            only_brighten=only_brighten,
        )
        is expected
    )


def _light(
    entity_id: str, *, range_start: float = 0, range_end: float = 100
) -> LightConfig:
    """Build a linear light mapping with a configurable activation range."""
    return LightConfig(
        entity_id=entity_id,
        name=entity_id,
        range_start=range_start,
        range_end=range_end,
        curve="linear",
        brightness_min=0,
        brightness_max=100,
    )


def _state(entity_id: str, state: str, brightness_pct: float | None = None) -> State:
    """Build a Home Assistant state with an optional brightness attribute."""
    attributes = (
        {"brightness": round(brightness_pct * 255 / 100)}
        if brightness_pct is not None
        else {}
    )
    return State(entity_id, state, attributes)


def test_plan_maps_actions_and_omits_unavailable_lights() -> None:
    """A plan maps, turns off, and turns on lights while omitting bad states."""
    plan = plan_light_actions(
        [
            _light("light.decrease"),
            _light("light.below_range", range_start=50),
            _light("light.off"),
            _light("light.missing"),
            _light("light.unavailable"),
        ],
        {
            "light.decrease": _state("light.decrease", "on", 80),
            "light.below_range": _state("light.below_range", "on", 40),
            "light.off": _state("light.off", "off"),
            "light.unavailable": _state("light.unavailable", "unavailable"),
        },
        30,
        only_brighten=False,
        zone_name="Test",
    )

    assert plan == [
        LightPlanEntry("light.decrease", LightAction.SET_BRIGHTNESS, 30),
        LightPlanEntry("light.below_range", LightAction.TURN_OFF),
        LightPlanEntry("light.off", LightAction.TURN_ON, 30),
    ]
