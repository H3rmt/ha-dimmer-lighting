"""Tests for pure dimmer-to-light brightness calculations."""

import math

import pytest

from custom_components.dimmer_lighting.roles.curves import (
    calculate_light_brightness_pct,
    evaluate_curve,
)


@pytest.mark.parametrize("curve", ["linear", "square", "sqrt", "focus"])
def test_curves_preserve_endpoints(curve: str) -> None:
    """Every curve maps normalized endpoints to themselves."""
    assert evaluate_curve(curve, 0) == pytest.approx(0)
    assert evaluate_curve(curve, 1) == pytest.approx(1)


def test_linear_mapping_uses_input_range_and_output_limits() -> None:
    """Linear maps the midpoint of its input range to output midpoint."""
    result = calculate_light_brightness_pct(
        50,
        dimmer_on=True,
        range_start=20,
        range_end=80,
        curve="linear",
        brightness_min_pct=10,
        brightness_max_pct=90,
    )

    assert result == 50


def test_mapping_is_off_below_start_or_when_dimmer_is_off() -> None:
    """A light below its configured activation range remains off."""
    arguments = {
        "range_start": 20,
        "range_end": 80,
        "curve": "linear",
        "brightness_min_pct": 2,
        "brightness_max_pct": 100,
    }
    assert calculate_light_brightness_pct(19, dimmer_on=True, **arguments) is None
    assert calculate_light_brightness_pct(50, dimmer_on=False, **arguments) is None


def test_mapping_clamps_to_maximum_after_range_end() -> None:
    """Input above range end produces the configured maximum output."""
    assert (
        calculate_light_brightness_pct(
            100,
            dimmer_on=True,
            range_start=20,
            range_end=80,
            curve="linear",
            brightness_min_pct=2,
            brightness_max_pct=100,
        )
        == 100
    )


@pytest.mark.parametrize(
    ("curve", "expected"),
    [
        ("linear", 0.5),
        ("square", 0.25),
        ("sqrt", math.sqrt(0.5)),
        ("focus", 0.2),
    ],
)
def test_curve_shapes(curve: str, expected: float) -> None:
    """Each configured curve applies its intended shape."""
    assert evaluate_curve(curve, 0.5) == pytest.approx(expected)
