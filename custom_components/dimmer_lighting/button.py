"""Zone action buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DimmerLightingConfigEntry
from .zone.controller import ZoneController


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DimmerLightingConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the zone delayed-off button."""
    async_add_entities([DelayedOffButton(entry, entry.runtime_data)])


class DelayedOffButton(ButtonEntity):
    """Schedule this zone to turn off unless new activity arrives."""

    _attr_has_entity_name = True
    _attr_name = "Delayed off"
    _attr_translation_key = "delayed_off"

    def __init__(self, entry: ConfigEntry, controller: ZoneController) -> None:
        """Initialize the entity for one zone."""
        self._controller = controller
        self._attr_unique_id = f"{entry.entry_id}_delayed_off"
        self._attr_device_info = DeviceInfo(
            identifiers={("dimmer_lighting", entry.entry_id)},
            name=entry.title,
            manufacturer="Dimmer Lighting",
        )

    async def async_press(self) -> None:
        """Schedule a cancellable off using the configured zone delay."""
        self._controller.schedule_delayed_off(
            self._controller.delayed_off_seconds, Context()
        )
