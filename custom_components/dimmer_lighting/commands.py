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
    transition: float | None = None,
) -> None:
    """Call ``light.turn_on`` for one or more entities."""
    service_data: dict[str, object] = {
        "entity_id": entity_ids,
        "brightness_pct": brightness_pct,
    }
    if transition is not None:
        service_data["transition"] = transition

    try:
        await hass.services.async_call(
            "light", "turn_on", service_data, blocking=True, context=context
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to set %s to %s%%", zone_name, entity_ids, brightness_pct
        )


async def async_turn_off_entities(
    hass: HomeAssistant,
    entity_ids: list[str],
    *,
    zone_name: str,
    context: Context,
    transition: float | None = None,
) -> None:
    """Call ``light.turn_off`` for one or more entities."""
    service_data: dict[str, object] = {"entity_id": entity_ids}
    if transition is not None:
        service_data["transition"] = transition

    try:
        await hass.services.async_call(
            "light", "turn_off", service_data, blocking=True, context=context
        )
    except HomeAssistantError:
        _LOGGER.exception("Zone %s failed to turn off %s", zone_name, entity_ids)


async def async_turn_on_switches(
    hass: HomeAssistant,
    entity_ids: list[str],
    *,
    zone_name: str,
    context: Context,
) -> None:
    """Call ``switch.turn_on`` for one or more zone switches."""
    await _async_call_switch_service(
        hass, "turn_on", entity_ids, zone_name=zone_name, context=context
    )


async def async_turn_off_switches(
    hass: HomeAssistant,
    entity_ids: list[str],
    *,
    zone_name: str,
    context: Context,
) -> None:
    """Call ``switch.turn_off`` for one or more zone switches."""
    await _async_call_switch_service(
        hass, "turn_off", entity_ids, zone_name=zone_name, context=context
    )


async def _async_call_switch_service(
    hass: HomeAssistant,
    service: str,
    entity_ids: list[str],
    *,
    zone_name: str,
    context: Context,
) -> None:
    """Call one switch service and log failures consistently."""
    try:
        await hass.services.async_call(
            "switch",
            service,
            {"entity_id": entity_ids},
            blocking=True,
            context=context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to %s switches %s", zone_name, service, entity_ids
        )
