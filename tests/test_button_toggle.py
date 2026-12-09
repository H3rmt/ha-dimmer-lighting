"""Button event handling and toggle decisions."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from custom_components.dimmer_lighting.config import ButtonConfig
from custom_components.dimmer_lighting.roles.buttons import handle_button_event


def _button() -> ButtonConfig:
    return ButtonConfig.from_subentry(
        {
            "entity_id": "event.wall",
            "name": "Wall",
            "click_brightness": 30,
            "double_click_brightness": 70,
            "click_event_type": "single",
            "double_click_event_type": "double",
            "hold_event_type": "long",
        }
    )


@pytest.mark.parametrize(
    ("current_pct", "event_type", "expected_pct"),
    [
        (10, "single", 30),
        (30, "single", 0),
        (80, "single", 0),
        (20, "double", 70),
        (70, "double", 0),
    ],
)
def test_click_events_toggle_to_the_configured_level_or_off(
    current_pct: float, event_type: str, expected_pct: float
) -> None:
    context = object()
    button = _button()
    zone = SimpleNamespace(
        buttons_by_entity={button.entity_id: button},
        zone_brightness=current_pct,
        zone_name="Test",
        debug_enabled=False,
        apply_zone_level=AsyncMock(),
    )

    asyncio.run(handle_button_event(zone, button.entity_id, event_type, context))

    zone.apply_zone_level.assert_awaited_once_with(
        pct=expected_pct,
        context=context,
        source_entity_id=button.entity_id,
    )


def test_hold_event_starts_the_fade_off_sequence() -> None:
    context = object()
    button = _button()
    zone = SimpleNamespace(
        buttons_by_entity={button.entity_id: button},
        zone_name="Test",
        debug_enabled=False,
        fade_off=AsyncMock(),
    )

    asyncio.run(handle_button_event(zone, button.entity_id, "long", context))

    zone.fade_off.assert_awaited_once_with(
        context=context,
        source_entity_id=button.entity_id,
    )


def test_button_config_uses_default_event_types_when_unset() -> None:
    button = ButtonConfig.from_subentry({"entity_id": "event.wall", "name": "Wall"})

    assert button.click_event_type == "click"
    assert button.double_click_event_type == "double_click"
    assert button.hold_event_type == "hold"
