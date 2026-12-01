"""Shared fixtures for zone controller test shells."""

import asyncio
from collections import deque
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
        controller.hass = object()
        controller.entry = SimpleNamespace(async_create_background_task=Mock())
        controller.zone_name = "Test"
        controller.dimmer_off_delay_seconds = 0
        controller.fade_off_seconds = 30
        controller.dimmer_configs = []
        controller.dimmer_entities = []
        controller.switch_configs = []
        controller.switch_entities = []
        controller._pending_dimmer_off_task = None
        controller._internal_contexts = deque()
        controller._internal_context_ids = set()
        controller._target_revision = 0
        controller._pending_target = None
        controller._target_changed = asyncio.Event()
        controller._target_worker = None
        controller._number_entity = None
        controller.target_pct = 0
        controller.applied_pct = 0
        controller.lock = asyncio.Lock()
        for name, value in overrides.items():
            setattr(controller, name, value)
        return controller

    return _make
