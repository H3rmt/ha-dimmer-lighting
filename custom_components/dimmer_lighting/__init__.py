"""Dimmer Lighting integration lifecycle."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.const import Platform

from .zone.controller import ZoneController
from .zone.listeners import async_setup_listeners

PLATFORMS = [Platform.NUMBER, Platform.BUTTON]

type DimmerLightingConfigEntry = ConfigEntry[ZoneController]


async def async_setup_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> None:
    """Set up one zone's controller and event listeners."""
    controller = ZoneController(hass, entry)
    entry.runtime_data = controller

    async def _async_reload_on_update(hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Reload the zone when its subentries or options change.

        Subentry create and delete do not reload the parent entry on their
        own, so this listener keeps the controller and listeners in sync.
        """
        hass.config_entries.async_schedule_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_reload_on_update))
    async_setup_listeners(hass, entry, controller)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> bool:
    """Unload one zone."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        entry.runtime_data.shutdown()
    return unloaded
