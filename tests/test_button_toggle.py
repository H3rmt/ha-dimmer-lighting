"""Button event recognition and toggle decisions."""

import pytest
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from custom_components.dimmer_lighting.config import ButtonConfig
from custom_components.dimmer_lighting.roles.buttons import (
    async_handle_button_event,
    is_recognized_event,
    should_turn_zone_off,
)


@pytest.mark.parametrize(
    ("current_pct", "target_pct", "expected"),
    [
        (29, 30, True),
        (30, 30, True),
        (31, 30, True),
        (70, 30, True),
        (10, 30, False),
        (0, 30, False),
    ],
)
def test_toggle_off_uses_one_point_margin(
    current_pct: float, target_pct: float, expected: bool
) -> None:
    """The target minus one point is the toggle-off threshold."""
    assert should_turn_zone_off(current_pct, target_pct) is expected


def test_custom_event_names_replace_the_defaults() -> None:
    """Only configured event names are recognized for a custom button."""
    button = ButtonConfig.from_subentry(
        {
            "entity_id": "event.wall",
            "name": "Wall",
            "click_event_type": "1_single",
            "double_click_event_type": "1_double",
            "hold_event_type": "1_hold",
        }
    )

    assert all(
        is_recognized_event(button, event)
        for event in ("1_single", "1_double", "1_hold")
    )
    assert not any(is_recognized_event(button, event) for event in ("click", "release"))


def test_default_event_names_are_recognized() -> None:
    """Unset event names match the conventional button event types."""
    button = ButtonConfig.from_subentry({"entity_id": "event.wall", "name": "Wall"})
    assert all(
        is_recognized_event(button, event)
        for event in ("click", "double_click", "hold")
    )


def test_hold_starts_the_fade_off_sequence() -> None:
    """A hold event delegates to the zone's dip-and-fade sequence."""
    context = object()
    zone = SimpleNamespace(
        is_internal_context=Mock(return_value=False),
        dimmer_configs=[object()],
        switch_configs=[],
        async_fade_off=AsyncMock(),
    )
    button = ButtonConfig.from_subentry({"entity_id": "event.wall", "name": "Wall"})

    asyncio.run(async_handle_button_event(zone, button, "event.wall", "hold", context))

    zone.async_fade_off.assert_awaited_once_with(context)
