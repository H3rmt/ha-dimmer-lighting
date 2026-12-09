"""Zone fade-off button."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .. import DimmerLightingConfigEntry
from ..zone.controller import ZoneController


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DimmerLightingConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the zone fade-off button."""
    async_add_entities([FadeOffButton(entry, entry.runtime_data)])


class FadeOffButton(ButtonEntity):
    """Dip the zone to acknowledge the press, then fade it to off."""

    _attr_has_entity_name = True
    _attr_name = "Fade off"
    _attr_translation_key = "fade_off"

    def __init__(self, entry: ConfigEntry, controller: ZoneController) -> None:
        """Initialize the entity for one zone."""
        self._controller = controller
        self._attr_unique_id = f"{entry.entry_id}_fade_off"
        self._attr_device_info = DeviceInfo(
            identifiers={("dimmer_lighting", entry.entry_id)},
            name=entry.title,
            manufacturer="Dimmer Lighting",
        )

    async def async_press(self) -> None:
        """Start the dip-and-fade sequence using the configured duration."""
        await self._controller.fade_off(
            context=Context(), source_entity_id=self.entity_id
        )
