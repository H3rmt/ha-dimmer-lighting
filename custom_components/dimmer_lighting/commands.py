"""Low-level Home Assistant service calls.

The only module that talks to ``hass.services``; everything above this layer
plans and decides, and :class:`ZoneController` is the only caller.
"""

import logging

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


async def async_turn_on_entities(
    hass: HomeAssistant,
    entity_ids: list[str],
    brightness_pct: float,
    *,
    zone_name: str,
    context: Context,
) -> None:
    """Call ``light.turn_on`` for one or more entities."""
    service_data: dict[str, object] = {
        "entity_id": entity_ids,
        "brightness_pct": brightness_pct,
    }
    try:
        await hass.services.async_call(
            "light", "turn_on", service_data, blocking=True, context=context
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to set light brightness: entities=%s target_pct=%s",
            zone_name,
            entity_ids,
            brightness_pct,
        )


async def async_turn_off_entities(
    hass: HomeAssistant,
    entity_ids: list[str],
    *,
    zone_name: str,
    context: Context,
) -> None:
    """Call ``light.turn_off`` for one or more entities."""
    service_data: dict[str, object] = {"entity_id": entity_ids}
    try:
        await hass.services.async_call(
            "light", "turn_off", service_data, blocking=True, context=context
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to turn lights off: entities=%s", zone_name, entity_ids
        )
