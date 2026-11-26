"""Button level selection behavior."""

import pytest

from custom_components.dimmer_lighting.button_controller import (
    hold_start_brightness_pct,
    should_turn_zone_off,
)


@pytest.mark.parametrize("current_brightness_pct", [29, 30, 31, 70])
def test_button_turns_zone_off_at_or_above_target_margin(
    current_brightness_pct: float,
) -> None:
    """A level at the target minus 1%, or above, toggles the zone off."""
    assert should_turn_zone_off([current_brightness_pct], 30)


def test_button_sets_target_when_current_level_is_below_margin() -> None:
    """A lower current level causes the button target to be applied."""
    assert not should_turn_zone_off([10], 30)


def test_button_sets_target_when_all_dimmers_are_off() -> None:
    """An empty active-dimmer list means the zone should turn on to target."""
    assert not should_turn_zone_off([], 30)


def test_non_fade_hold_uses_click_level_minus_hold_amount() -> None:
    """Wait-then-off hold mode starts at the configured reduced click level."""
    assert hold_start_brightness_pct(33, 15) == 18


def test_non_fade_hold_brightness_never_goes_below_one_percent() -> None:
    """Clamp the hold start level to a valid non-zero brightness."""
    assert hold_start_brightness_pct(10, 15) == 1
