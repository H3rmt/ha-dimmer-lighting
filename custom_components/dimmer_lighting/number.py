"""Zone brightness target entity."""

from __future__ import annotations

from homeassistant.components.number import NumberMode, RestoreNumber
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE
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
    """Set up the zone brightness number."""
    async_add_entities([ZoneBrightnessNumber(entry, entry.runtime_data)])


class ZoneBrightnessNumber(RestoreNumber):
    """Set and display the currently applied zone level."""

    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_value = 0.0
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _attr_has_entity_name = True
    _attr_name = "Brightness"
    _attr_translation_key = "brightness"

    def __init__(self, entry: ConfigEntry, controller: ZoneController) -> None:
        """Initialize the entity for one zone."""
        self._controller = controller
        self._attr_unique_id = f"{entry.entry_id}_brightness"
        self._attr_native_value = round(controller.applied_pct)
        self._attr_device_info = DeviceInfo(
            identifiers={("dimmer_lighting", entry.entry_id)},
            name=entry.title,
            manufacturer="Dimmer Lighting",
        )

    async def async_added_to_hass(self) -> None:
        """Restore the last level, then register for applied-level updates."""
        await super().async_added_to_hass()
        restored = await self.async_get_last_number_data()
        if restored is not None and restored.native_value is not None:
            self._controller.restore_applied_level(restored.native_value)
        self._controller.register_number_entity(self)

    async def async_set_native_value(self, value: float) -> None:
        """Request a new zone target from a dashboard or automation."""
        # A fresh Context is deliberate: Home Assistant does not hand the
        # caller's context to this method, and reusing an automation's context
        # would let the zone mark it internal, silently ignoring that
        # automation's later direct actions on this zone's entities.
        await self._controller.async_apply_zone_level(
            pct=float(value),
            only_brighten=False,
            context=Context(),
        )
