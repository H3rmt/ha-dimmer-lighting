"""Low-level Home Assistant light service calls."""

import logging

from homeassistant.core import Context, HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)


def brightness_percent(state: State | None) -> float | None:
    """Convert a light state's 0-255 brightness attribute to a percentage."""
    if state is None:
        return None

    brightness = state.attributes.get("brightness")
    if brightness is None:
        return None
    return round(float(brightness) * 100 / 255, 1)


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
