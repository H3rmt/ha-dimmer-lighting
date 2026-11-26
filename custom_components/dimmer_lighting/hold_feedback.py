"""Transient scene pulse used to acknowledge a button hold."""

import asyncio
import logging
from uuid import uuid4

from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .light_actions import async_turn_on_entities

_LOGGER = logging.getLogger(__name__)
_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)
_PULSE_TRANSITION_SECONDS = 0.15
_PULSE_DWELL_SECONDS = 0.25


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
    """Pulse dimmers to the acknowledgement level and restore their snapshot."""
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
        await async_turn_on_entities(
            hass,
            entity_ids,
            brightness_pct,
            zone_name=zone_name,
            context=context,
            transition=_PULSE_TRANSITION_SECONDS,
        )
        await asyncio.sleep(_PULSE_DWELL_SECONDS)
    finally:
        try:
            await hass.services.async_call(
                "scene",
                "turn_on",
                {"entity_id": scene_entity, "transition": _PULSE_TRANSITION_SECONDS},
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
