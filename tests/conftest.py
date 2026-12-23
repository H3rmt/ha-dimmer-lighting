"""Shared fixtures for zone controller test shells."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from custom_components.dimmer_lighting.zone.controller import ZoneController


@pytest.fixture
def make_zone_controller():
    """Build a ZoneController shell without running __init__.

    Keyword overrides are set as instance attributes, so tests can replace
    configuration values, collaborator methods, or mocks before exercising
    individual methods in isolation.
    """

    def _make(**overrides) -> ZoneController:
        controller = object.__new__(ZoneController)
        controller.hass = SimpleNamespace(
            states=SimpleNamespace(get=lambda entity_id: None)
        )
        controller.entry = SimpleNamespace(async_create_background_task=Mock())
        controller.zone_name = "Test"
        controller.debug_enabled = False
        controller.dimmer_off_delay_seconds = 0
        controller.fade_off_seconds = 30
        controller.hold_dim_amount = 15.0
        controller.light_configs = []
        controller.dimmer_configs = []
        controller.dimmer_by_entity = {}
        controller.button_configs = []
        controller.buttons_by_entity = {}
        controller.switch_configs = []
        controller.switch_by_entity = {}
        controller.zone_brightness = 0.0
        controller.set_zone_level_lock = asyncio.Lock()
        controller._apply_revision = 0
        controller._light_entity = None
        controller._pending_dimmer_off_task = None
        controller._pending_fade_off_task = None
        controller._expected_dimmer_updates = {}
        controller.executor = SimpleNamespace(
            execute_light_plan=Mock(return_value=[]),
            execute_dimmer_plan=Mock(return_value=[]),
            execute_switch_plan=Mock(return_value=[]),
        )
        for name, value in overrides.items():
            setattr(controller, name, value)
        return controller

    return _make
