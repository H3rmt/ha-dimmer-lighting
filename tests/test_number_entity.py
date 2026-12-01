"""Tests for the zone brightness number entity."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from homeassistant.components.number import NumberExtraStoredData

from custom_components.dimmer_lighting.number import ZoneBrightnessNumber


def _entity(controller: SimpleNamespace) -> ZoneBrightnessNumber:
    """Build the entity against a mocked controller and entry."""
    controller.applied_pct = 42.0
    return ZoneBrightnessNumber(
        SimpleNamespace(entry_id="entry", title="Zone"), controller
    )


def test_restored_value_seeds_the_controller_before_registering() -> None:
    """The entity hands its restored level to the controller, then registers."""
    controller = SimpleNamespace(
        restore_applied_level=Mock(),
        register_number_entity=Mock(),
    )
    entity = _entity(controller)
    restored = NumberExtraStoredData(
        native_max_value=100,
        native_min_value=0,
        native_step=1,
        native_unit_of_measurement=None,
        native_value=55,
    )

    with (
        patch(
            "homeassistant.components.number.RestoreNumber.async_get_last_number_data",
            AsyncMock(return_value=restored),
        ),
        patch(
            "homeassistant.components.number.RestoreNumber.async_added_to_hass",
            AsyncMock(),
        ),
    ):
        asyncio.run(entity.async_added_to_hass())

    controller.restore_applied_level.assert_called_once_with(55)
    controller.register_number_entity.assert_called_once_with(entity)


def test_missing_restore_data_still_registers() -> None:
    """Without restored data the entity registers the controller directly."""
    controller = SimpleNamespace(
        restore_applied_level=Mock(),
        register_number_entity=Mock(),
    )
    entity = _entity(controller)

    with (
        patch(
            "homeassistant.components.number.RestoreNumber.async_get_last_number_data",
            AsyncMock(return_value=None),
        ),
        patch(
            "homeassistant.components.number.RestoreNumber.async_added_to_hass",
            AsyncMock(),
        ),
    ):
        asyncio.run(entity.async_added_to_hass())

    controller.restore_applied_level.assert_not_called()
    controller.register_number_entity.assert_called_once_with(entity)
