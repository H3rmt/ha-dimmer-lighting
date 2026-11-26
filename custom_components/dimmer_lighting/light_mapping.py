"""Calculate and apply per-light brightness mappings."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping, Sequence
from typing import Any

from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import Context, HomeAssistant

from .const import (
    CONF_CURVE,
    CONF_LIGHT_BRIGHTNESS_MAX,
    CONF_LIGHT_BRIGHTNESS_MIN,
    CONF_RANGE_END,
    CONF_RANGE_START,
)
from .curves import calculate_light_brightness_pct
from .light_actions import (
    async_turn_off_entities,
    async_turn_on_entities,
    brightness_percent,
)

_LOGGER = logging.getLogger(__name__)
_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)


async def async_apply_light_mappings(
    hass: HomeAssistant,
    light_configs: Sequence[Mapping[str, Any]],
    dimmer_pct: float,
    *,
    dimmer_on: bool,
    only_brighten: bool,
    zone_name: str,
    context: Context,
    debug_enabled: bool,
    transition: float | None = None,
) -> None:
    """Calculate targets and send needed light calls concurrently."""
    calls = []
    for config in light_configs:
        entity_id = config[CONF_ENTITY_ID]
        state = hass.states.get(entity_id)
        if state is None or state.state in {"unknown", "unavailable"}:
            continue

        try:
            target_pct = calculate_light_brightness_pct(
                dimmer_pct,
                dimmer_on=dimmer_on,
                range_start=config[CONF_RANGE_START],
                range_end=config[CONF_RANGE_END],
                curve=config[CONF_CURVE],
                brightness_min_pct=config[CONF_LIGHT_BRIGHTNESS_MIN],
                brightness_max_pct=config[CONF_LIGHT_BRIGHTNESS_MAX],
            )
        except KeyError, ValueError:
            _LOGGER.exception(
                "Zone %s has an invalid mapping for %s", zone_name, entity_id
            )
            continue

        current_pct = brightness_percent(state)
        action = "skip"
        if target_pct is None:
            if not only_brighten and state.state == "on":
                action = "turn_off"
                calls.append(
                    async_turn_off_entities(
                        hass,
                        [entity_id],
                        zone_name=zone_name,
                        context=context,
                        transition=transition,
                    )
                )
        elif state.state != "on" or current_pct is None:
            action = "turn_on"
            calls.append(
                async_turn_on_entities(
                    hass,
                    [entity_id],
                    target_pct,
                    zone_name=zone_name,
                    context=context,
                    transition=transition,
                )
            )
        elif only_brighten:
            if target_pct > current_pct + 0.5:
                action = "brighten"
                calls.append(
                    async_turn_on_entities(
                        hass,
                        [entity_id],
                        target_pct,
                        zone_name=zone_name,
                        context=context,
                        transition=transition,
                    )
                )
        elif abs(target_pct - current_pct) > 0.5:
            action = "set_brightness"
            calls.append(
                async_turn_on_entities(
                    hass,
                    [entity_id],
                    target_pct,
                    zone_name=zone_name,
                    context=context,
                    transition=transition,
                )
            )

        if debug_enabled:
            _DEBUG_LOGGER.info(
                "Zone %s light mapping: entity=%s dimmer=%s%% target=%s%% "
                "increase_only=%s action=%s",
                zone_name,
                entity_id,
                dimmer_pct,
                target_pct,
                only_brighten,
                action,
            )

    if calls:
        await asyncio.gather(*calls)


async def async_sync_dimmers(
    hass: HomeAssistant,
    dimmer_entities: list[str],
    target_brightness_pct: float | None,
    *,
    zone_name: str,
    context: Context,
    transition: float | None = None,
) -> None:
    """Sync available dimmers after mapped-light commands have been sent."""
    if target_brightness_pct is None:
        entity_ids = [
            entity_id
            for entity_id in dimmer_entities
            if (state := hass.states.get(entity_id)) is not None and state.state == "on"
        ]
        if entity_ids:
            await async_turn_off_entities(
                hass,
                entity_ids,
                zone_name=zone_name,
                context=context,
                transition=transition,
            )
        return

    entity_ids = []
    for entity_id in dimmer_entities:
        state = hass.states.get(entity_id)
        if state is None or state.state in {"unknown", "unavailable"}:
            continue
        current_pct = brightness_percent(state)
        if (
            state.state != "on"
            or current_pct is None
            or abs(current_pct - target_brightness_pct) > 0.5
        ):
            entity_ids.append(entity_id)

    if entity_ids:
        await async_turn_on_entities(
            hass,
            entity_ids,
            target_brightness_pct,
            zone_name=zone_name,
            context=context,
        )
