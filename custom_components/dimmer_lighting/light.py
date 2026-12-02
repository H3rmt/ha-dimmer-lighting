"""Virtual light entity for controlling one lighting zone."""

from __future__ import annotations

from typing import Any, override

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_BRIGHTNESS_PCT,
    ATTR_TRANSITION,
    ColorMode,
    LightEntity,
    LightEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.util.color import brightness_to_value, value_to_brightness

from . import DimmerLightingConfigEntry
from .zone.controller import ZoneController


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DimmerLightingConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the zone light."""
    async_add_entities([ZoneLight(entry, entry.runtime_data)])


class ZoneLight(LightEntity, RestoreEntity):
    """Control and report one zone as a standard Home Assistant light."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}
    _attr_supported_features = LightEntityFeature.TRANSITION

    def __init__(self, entry: ConfigEntry, controller: ZoneController) -> None:
        """Initialize the light for one zone."""
        self._controller = controller
        self._attr_unique_id = f"{entry.entry_id}_light"
        self._attr_device_info = DeviceInfo(
            identifiers={("dimmer_lighting", entry.entry_id)},
            name=entry.title,
            manufacturer="Dimmer Lighting",
        )
        self._attr_is_on = controller.applied_pct > 0
        self._attr_brightness = (
            value_to_brightness((1, 100), controller.applied_pct)
            if self._attr_is_on
            else None
        )
        self._attr_color_mode = ColorMode.BRIGHTNESS if self._attr_is_on else None

    @override
    async def async_added_to_hass(self) -> None:
        """Restore the last zone level before registering for updates."""
        await super().async_added_to_hass()
        if (last_state := await self.async_get_last_state()) is not None:
            if last_state.state == "on":
                brightness = last_state.attributes.get(ATTR_BRIGHTNESS)
                if brightness is None:
                    pct = self._controller.default_turn_on_brightness
                elif brightness == 0:
                    pct = 0
                else:
                    pct = brightness_to_value((1, 100), brightness)
                self._controller.restore_applied_level(pct)
            elif last_state.state == "off":
                self._controller.restore_applied_level(0)
        self._controller.register_light_entity(self)

    @override
    async def async_turn_on(self, **kwargs: Any) -> None:
        """Set the zone on, optionally to a requested brightness and transition."""
        brightness_pct = kwargs.get(ATTR_BRIGHTNESS_PCT)
        brightness = kwargs.get(ATTR_BRIGHTNESS)
        if brightness_pct is not None:
            pct = float(brightness_pct)
        elif brightness is not None:
            pct = (
                brightness_to_value((1, 100), int(brightness)) if brightness > 0 else 0
            )
        elif self._controller.target_pct > 0:
            pct = self._controller.target_pct
        else:
            pct = self._controller.default_turn_on_brightness

        await self._controller.async_apply_zone_level(
            pct=pct,
            only_brighten=False,
            context=Context(),
            transition=kwargs.get(ATTR_TRANSITION),
        )

    @override
    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the zone off, optionally over the requested transition."""
        await self._controller.async_apply_zone_level(
            pct=0,
            only_brighten=False,
            context=Context(),
            transition=kwargs.get(ATTR_TRANSITION),
        )
