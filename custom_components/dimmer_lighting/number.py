"""Zone brightness target entity."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
from homeassistant.core import Context, HomeAssistant
from homeassistant.config_entries import ConfigEntry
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


class ZoneBrightnessNumber(NumberEntity):
    """Set and display the currently applied zone level."""

    _attr_native_min_value = 0
    _attr_native_max_value = 100
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER
    _attr_has_entity_name = True
    _attr_name = "Brightness"
    _attr_translation_key = "brightness"

    def __init__(self, entry: ConfigEntry, controller: ZoneController) -> None:
        """Initialize the entity for one zone."""
        self._controller = controller
        self._attr_unique_id = f"{entry.entry_id}_brightness"
        self._attr_device_info = {
            "identifiers": {("dimmer_lighting", entry.entry_id)},
            "name": entry.title,
            "manufacturer": "Dimmer Lighting",
        }

    @property
    def native_value(self) -> float:
        """Return the zone's applied level, including software fade progress."""
        return round(self._controller.applied_pct, 1)

    async def async_added_to_hass(self) -> None:
        """Register for updates once the entity is attached to Home Assistant."""
        await super().async_added_to_hass()
        self._controller.register_number_entity(self)

    async def async_set_native_value(self, value: float) -> None:
        """Request a new zone target from a dashboard or automation."""
        await self._controller.async_apply_zone_level(
            pct=float(value),
            only_brighten=False,
            context=Context(),
        )
