"""Tests for typed subentry config parsing."""

from custom_components.dimmer_lighting.config import (
    ButtonConfig,
    DimmerConfig,
    LightConfig,
    SwitchConfig,
)


def test_dimmer_config_applies_turn_on_default() -> None:
    """A dimmer config applies its default and respects a stored override."""
    config = DimmerConfig.from_subentry({"entity_id": "light.wall", "name": "Wall"})
    assert config.entity_id == "light.wall"
    assert config.turn_on_brightness == 30
    configured = DimmerConfig.from_subentry(
        {"entity_id": "light.wall", "name": "Wall", "turn_on_brightness": 35}
    )
    assert configured.turn_on_brightness == 35


def test_switch_config_applies_turn_on_default() -> None:
    """A switch defaults to 30% and accepts a configured activation level."""
    config = SwitchConfig.from_subentry({"entity_id": "switch.wall", "name": "Wall"})
    assert config.turn_on_brightness == 30

    configured = SwitchConfig.from_subentry(
        {
            "entity_id": "switch.wall",
            "name": "Wall",
            "turn_on_brightness": 45,
        }
    )
    assert configured.turn_on_brightness == 45


def test_light_config_parses_mapping() -> None:
    """A light subentry parses into its mapping fields."""
    config = LightConfig.from_subentry(
        {
            "entity_id": "light.ceiling",
            "name": "Ceiling",
            "range_start": 10,
            "range_end": 90,
            "curve": "sqrt",
            "brightness_min": 2,
            "brightness_max": 100,
        }
    )
    assert config.range_start == 10
    assert config.range_end == 90
    assert config.curve == "sqrt"
    assert config.brightness_min == 2
    assert config.brightness_max == 100


def test_button_config_applies_runtime_defaults() -> None:
    """A button with unset fields uses the documented defaults."""
    config = ButtonConfig.from_subentry({"entity_id": "event.wall", "name": "Wall"})
    assert config.click_event_type == "click"
    assert config.double_click_event_type == "double_click"
    assert config.hold_event_type == "hold"
    assert config.click_brightness == 30
    assert config.double_click_brightness == 80
    assert config.hold_dim_amount == 15
    assert config.hold_off_delay_seconds == 30
    assert config.fade_out_on_hold is False


def test_button_config_parses_provided_values() -> None:
    """Configured values override the button defaults."""
    config = ButtonConfig.from_subentry(
        {
            "entity_id": "event.wall",
            "name": "Wall",
            "click_event_type": "1_single",
            "click_brightness": 40,
            "double_click_brightness": 90,
            "hold_dim_amount": 10,
            "hold_off_delay_seconds": 60,
            "fade_out_on_hold": True,
        }
    )
    assert config.click_event_type == "1_single"
    assert config.click_brightness == 40
    assert config.double_click_brightness == 90
    assert config.hold_dim_amount == 10
    assert config.hold_off_delay_seconds == 60
    assert config.fade_out_on_hold is True
