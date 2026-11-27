"""Tests for the pure per-light action policy and command planning."""

import pytest
from homeassistant.core import State

from custom_components.dimmer_lighting.config import LightConfig
from custom_components.dimmer_lighting.roles.lights import (
    LightAction,
    LightPlanEntry,
    decide_light_action,
    plan_light_actions,
)
from custom_components.dimmer_lighting.utils import brightness_percent


def test_increase_only_never_dims_a_light() -> None:
    """A dimmer decrease may not lower a light's brightness."""
    assert (
        decide_light_action(
            state_on=True,
            current_pct=80,
            target_pct=30,
            only_brighten=True,
        )
        is LightAction.SKIP
    )


@pytest.mark.parametrize(
    ("current_pct", "target_pct", "expected"),
    [
        (30, 30, LightAction.SKIP),
        (30, 30.4, LightAction.SKIP),
    ],
)
def test_increase_only_ignores_changes_within_tolerance(
    current_pct: float, target_pct: float, expected: LightAction
) -> None:
    """Brightness changes within the tolerance are skipped."""
    assert (
        decide_light_action(
            state_on=True,
            current_pct=current_pct,
            target_pct=target_pct,
            only_brighten=True,
        )
        is expected
    )


def test_decrease_applies_the_mapped_target() -> None:
    """Without the increase-only policy, a lower target is applied."""
    assert (
        decide_light_action(
            state_on=True,
            current_pct=80,
            target_pct=30,
            only_brighten=False,
        )
        is LightAction.SET_BRIGHTNESS
    )


def test_equal_target_is_skipped_without_increase_only() -> None:
    """An already-matching light is left alone."""
    assert (
        decide_light_action(
            state_on=True,
            current_pct=30,
            target_pct=30.4,
            only_brighten=False,
        )
        is LightAction.SKIP
    )


@pytest.mark.parametrize("only_brighten", [True, False])
def test_off_light_turns_on_to_the_target(only_brighten: bool) -> None:
    """A light that is off turns on at the mapped target."""
    assert (
        decide_light_action(
            state_on=False,
            current_pct=None,
            target_pct=50,
            only_brighten=only_brighten,
        )
        is LightAction.TURN_ON
    )


def test_on_light_without_brightness_is_set_explicitly() -> None:
    """An on-state without a brightness attribute still receives the target."""
    assert (
        decide_light_action(
            state_on=True,
            current_pct=None,
            target_pct=50,
            only_brighten=True,
        )
        is LightAction.TURN_ON
    )


def test_increase_only_never_turns_a_light_off() -> None:
    """Below-range targets keep the light on when only brightening."""
    assert (
        decide_light_action(
            state_on=True,
            current_pct=40,
            target_pct=None,
            only_brighten=True,
        )
        is LightAction.SKIP
    )


def test_decrease_below_range_turns_the_light_off() -> None:
    """A decrease to below the light's range turns it off."""
    assert (
        decide_light_action(
            state_on=True,
            current_pct=40,
            target_pct=None,
            only_brighten=False,
        )
        is LightAction.TURN_OFF
    )


@pytest.mark.parametrize("only_brighten", [True, False])
def test_off_light_stays_off_below_its_range(only_brighten: bool) -> None:
    """A light that is already off is not commanded when the target is off."""
    assert (
        decide_light_action(
            state_on=False,
            current_pct=None,
            target_pct=None,
            only_brighten=only_brighten,
        )
        is LightAction.SKIP
    )


def _linear_light(entity_id: str = "light.one") -> LightConfig:
    """A light mapping whose output percentage equals the dimmer percentage."""
    return LightConfig(
        entity_id=entity_id,
        name="One",
        range_start=0,
        range_end=100,
        curve="linear",
        brightness_min=0,
        brightness_max=100,
    )


def _state(state: str, brightness: float | None = None) -> State:
    """Build a light state, optionally with a brightness attribute."""
    attributes = {"brightness": round(brightness * 255 / 100)} if brightness else {}
    return State("light.one", state, attributes)


def test_plan_sets_brightness_on_a_decrease() -> None:
    """A decrease maps every in-range light to a set-brightness command."""
    plan = plan_light_actions(
        [_linear_light()],
        {"light.one": _state("on", 80)},
        30,
        dimmer_on=True,
        only_brighten=False,
        zone_name="Test",
    )

    assert plan == [
        LightPlanEntry(
            entity_id="light.one",
            action=LightAction.SET_BRIGHTNESS,
            target_pct=30,
        )
    ]


def test_plan_skips_lights_within_tolerance() -> None:
    """A light already at its mapped target produces a skip entry."""
    plan = plan_light_actions(
        [_linear_light()],
        {"light.one": _state("on", 30)},
        30,
        dimmer_on=True,
        only_brighten=False,
        zone_name="Test",
    )

    assert plan == [
        LightPlanEntry(
            entity_id="light.one",
            action=LightAction.SKIP,
            target_pct=30,
        )
    ]


def test_plan_omits_unavailable_and_missing_lights() -> None:
    """Lights without a usable state get no plan entry at all."""
    plan = plan_light_actions(
        [
            _linear_light("light.one"),
            _linear_light("light.two"),
            _linear_light("light.three"),
        ],
        {
            "light.one": None,
            "light.two": _state("unavailable"),
        },
        50,
        dimmer_on=True,
        only_brighten=False,
        zone_name="Test",
    )

    assert plan == []


def test_plan_keeps_below_range_light_off_when_only_brightening() -> None:
    """An on light below its range is not turned off by an increase."""
    config = LightConfig(
        entity_id="light.one",
        name="One",
        range_start=50,
        range_end=100,
        curve="linear",
        brightness_min=2,
        brightness_max=100,
    )
    plan = plan_light_actions(
        [config],
        {"light.one": _state("on", 10)},
        30,
        dimmer_on=True,
        only_brighten=True,
        zone_name="Test",
    )

    assert plan == [LightPlanEntry(entity_id="light.one", action=LightAction.SKIP)]


def test_plan_round_trip_uses_state_brightness() -> None:
    """The plan reads the light's current level from its brightness attribute."""
    state = _state("on", 40)
    assert brightness_percent(state) == pytest.approx(40)
