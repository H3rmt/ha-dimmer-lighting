"""Button level selection behavior."""

import pytest

from custom_components.dimmer_lighting.config import ButtonConfig
from custom_components.dimmer_lighting.roles.buttons import (
    HoldOffMode,
    decide_hold_off_mode,
    is_recognized_event,
    should_turn_zone_off,
)


@pytest.mark.parametrize("current_brightness_pct", [29, 30, 31, 70])
def test_button_turns_zone_off_at_or_above_target_margin(
    current_brightness_pct: float,
) -> None:
    """A level at the target minus 1%, or above, toggles the zone off."""
    assert should_turn_zone_off(current_brightness_pct, 30)


def test_button_sets_target_when_current_level_is_below_margin() -> None:
    """A lower current level causes the button target to be applied."""
    assert not should_turn_zone_off(10, 30)


def test_button_sets_target_when_all_dimmers_are_off() -> None:
    """An empty active-dimmer list means the zone should turn on to target."""
    assert not should_turn_zone_off(0, 30)


def test_fade_out_takes_precedence_over_the_delay() -> None:
    """Fade mode uses the delay as the fade duration instead of waiting."""
    assert decide_hold_off_mode(True, 30) == HoldOffMode.FADE
    assert decide_hold_off_mode(True, 0) == HoldOffMode.FADE


def test_positive_delay_waits_before_turning_off() -> None:
    """Without fade, a positive delay schedules the turn-off."""
    assert decide_hold_off_mode(False, 30) == HoldOffMode.DELAYED


def test_zero_delay_turns_off_immediately() -> None:
    """Without fade and without delay, the zone turns off at once."""
    assert decide_hold_off_mode(False, 0) == HoldOffMode.IMMEDIATE


def test_default_event_type_names_are_recognized() -> None:
    """A button with unset event names still recognizes the HA defaults."""
    button = ButtonConfig.from_subentry({"entity_id": "event.wall", "name": "Wall"})
    assert is_recognized_event(button, "click")
    assert is_recognized_event(button, "double_click")
    assert is_recognized_event(button, "hold")


def test_custom_event_type_names_are_recognized() -> None:
    """Configured event names override the defaults."""
    button = ButtonConfig.from_subentry(
        {
            "entity_id": "event.wall",
            "name": "Wall",
            "click_event_type": "1_single",
            "double_click_event_type": "1_double",
            "hold_event_type": "1_hold",
        }
    )
    assert is_recognized_event(button, "1_single")
    assert is_recognized_event(button, "1_double")
    assert is_recognized_event(button, "1_hold")
    assert not is_recognized_event(button, "click")
    assert not is_recognized_event(button, "release")
