"""Tests for per-light brightness planning."""

from custom_components.dimmer_lighting.config import LightConfig
from custom_components.dimmer_lighting.roles.lights import (
    LightPlanEntry,
    plan_light_actions,
)


def _light(
    entity_id: str,
    *,
    range_start: float = 0,
    range_end: float = 100,
    brightness_min: float = 0,
    brightness_max: float = 100,
    curve: str = "linear",
) -> LightConfig:
    return LightConfig(
        entity_id=entity_id,
        range_start=range_start,
        range_end=range_end,
        curve=curve,
        brightness_min=brightness_min,
        brightness_max=brightness_max,
    )


def test_plan_maps_zone_level_through_each_light_configuration() -> None:
    plan = plan_light_actions(
        30,
        [
            _light("light.linear"),
            _light("light.limited", brightness_min=20, brightness_max=80),
            _light("light.below_range", range_start=50),
        ],
        zone_name="Test",
    )

    assert plan == [
        LightPlanEntry("light.linear", 30),
        LightPlanEntry("light.limited", 38),
        LightPlanEntry("light.below_range", None),
    ]


def test_plan_uses_curve_and_skips_invalid_mappings() -> None:
    plan = plan_light_actions(
        50,
        [
            _light("light.square", curve="square"),
            _light("light.invalid", curve="not-a-curve"),
        ],
        zone_name="Test",
    )

    assert plan == [LightPlanEntry("light.square", 25)]


def test_zero_level_is_planned_as_off() -> None:
    assert plan_light_actions(
        0,
        [_light("light.at-zero")],
        zone_name="Test",
    ) == [LightPlanEntry("light.at-zero", None)]
