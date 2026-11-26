"""Dimmer Lighting integration."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.core import HomeAssistant

from .const import SUBENTRY_BUTTON, SUBENTRY_DIMMER, SUBENTRY_LIGHT


@dataclass
class DimmerLightingRuntimeData:
    """Role subentries for one zone, ready for the controller to consume."""

    dimmers: tuple[ConfigSubentry, ...]
    lights: tuple[ConfigSubentry, ...]
    buttons: tuple[ConfigSubentry, ...]


type DimmerLightingConfigEntry = ConfigEntry[DimmerLightingRuntimeData]


async def async_setup_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> None:
    """Set up one zone and collect its configured roles."""
    entry.runtime_data = DimmerLightingRuntimeData(
        dimmers=tuple(entry.get_subentries_of_type(SUBENTRY_DIMMER)),
        lights=tuple(entry.get_subentries_of_type(SUBENTRY_LIGHT)),
        buttons=tuple(entry.get_subentries_of_type(SUBENTRY_BUTTON)),
    )


async def async_unload_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> bool:
    """Unload one zone."""
    return True
