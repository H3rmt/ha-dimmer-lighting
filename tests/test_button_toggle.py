"""Button level selection behavior."""

import pytest

from custom_components.dimmer_lighting.listeners import should_turn_zone_off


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
