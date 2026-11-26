"""Dimmer Lighting integration."""

from dataclasses import dataclass
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant


@dataclass
class DimmerLightingRuntimeData:
    """Runtime data for one configured lighting setup."""

    settings: dict[str, Any]


type DimmerLightingConfigEntry = ConfigEntry[DimmerLightingRuntimeData]


async def async_setup_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> None:
    """Set up one lighting setup from a config entry."""
    entry.runtime_data = DimmerLightingRuntimeData(
        settings={**entry.data, **entry.options}
    )


async def async_unload_entry(
    hass: HomeAssistant, entry: DimmerLightingConfigEntry
) -> bool:
    """Unload one lighting setup."""
    return True
