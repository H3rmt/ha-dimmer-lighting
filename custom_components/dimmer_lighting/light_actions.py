"""Home Assistant light and scene service calls for Dimmer Lighting."""

import asyncio
import logging
from uuid import uuid4

from homeassistant.core import Context, HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)
_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_HOLD_ACK_TRANSITION_SECONDS = 0.15
_HOLD_ACK_DWELL_SECONDS = 0.25


def brightness_percent(state: State | None) -> float | None:
    """Convert a light state's 0-255 brightness attribute to a percentage."""
    if state is None:
        return None

    brightness = state.attributes.get("brightness")
    if brightness is None:
        return None
    return round(float(brightness) * 100 / 255, 1)


async def async_turn_on_dimmers(
    hass: HomeAssistant,
    entity_ids: list[str],
    brightness_pct: float,
    *,
    zone_name: str,
    context: Context,
) -> None:
    """Set the zone dimmers to a brightness percentage."""
    try:
        await hass.services.async_call(
            "light",
            "turn_on",
            {"entity_id": entity_ids, "brightness_pct": brightness_pct},
            blocking=True,
            context=context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to set dimmers %s to %s%%",
            zone_name,
            entity_ids,
            brightness_pct,
        )


async def async_turn_off_dimmers(
    hass: HomeAssistant,
    entity_ids: list[str],
    *,
    zone_name: str,
    context: Context,
    transition: float | None = None,
) -> None:
    """Turn off the zone dimmers, optionally using a light transition."""
    service_data: dict[str, object] = {"entity_id": entity_ids}
    if transition is not None:
        service_data["transition"] = transition

    try:
        await hass.services.async_call(
            "light",
            "turn_off",
            service_data,
            blocking=True,
            context=context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to turn off dimmers %s", zone_name, entity_ids
        )


async def async_pulse_dimmers_for_hold(
    hass: HomeAssistant,
    entity_ids: list[str],
    brightness_pct: float,
    *,
    zone_name: str,
    button_entity: str,
    context: Context,
    debug_enabled: bool,
) -> None:
    """Briefly dim the zone, then restore the dimmers' exact prior states."""
    scene_id = f"dimmer_hold_ack_{uuid4().hex}"
    scene_entity = f"scene.{scene_id}"

    try:
        await hass.services.async_call(
            "scene",
            "create",
            {"scene_id": scene_id, "snapshot_entities": entity_ids},
            blocking=True,
            context=context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s could not snapshot dimmers for hold feedback", zone_name
        )
        return

    if debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s hold acknowledgement: button=%s dimmers=%s temporary_level=%s%%",
            zone_name,
            button_entity,
            entity_ids,
            brightness_pct,
        )

    try:
        await hass.services.async_call(
            "light",
            "turn_on",
            {
                "entity_id": entity_ids,
                "brightness_pct": brightness_pct,
                "transition": _HOLD_ACK_TRANSITION_SECONDS,
            },
            blocking=True,
            context=context,
        )
        await asyncio.sleep(_HOLD_ACK_DWELL_SECONDS)
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s could not pulse dimmers for hold feedback", zone_name
        )
    finally:
        try:
            await hass.services.async_call(
                "scene",
                "turn_on",
                {"entity_id": scene_entity, "transition": _HOLD_ACK_TRANSITION_SECONDS},
                blocking=True,
                context=context,
            )
        except HomeAssistantError:
            _LOGGER.exception(
                "Zone %s could not restore hold feedback snapshot", zone_name
            )
        finally:
            try:
                await hass.services.async_call(
                    "scene",
                    "delete",
                    {"entity_id": scene_entity},
                    blocking=True,
                    context=context,
                )
            except HomeAssistantError:
                _LOGGER.exception(
                    "Zone %s could not remove hold feedback scene", zone_name
                )
