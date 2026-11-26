"""Dimmer Lighting integration lifecycle."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .listeners import async_setup_listeners
from .zone_controller import ZoneController

type DimmerLightingConfigEntry = ConfigEntry[ZoneController]


async def async_setup_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> None:
    """Set up one zone's controller and event listeners."""
    controller = ZoneController(hass, entry)
    entry.runtime_data = controller
    async_setup_listeners(hass, entry, controller)


async def async_unload_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> bool:
    """Unload one zone."""
    return True
