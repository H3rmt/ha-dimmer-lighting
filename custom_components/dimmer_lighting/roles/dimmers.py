"""Dimmer input interpretation and synchronization planning for one zone."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.core import Context, State

from ..config import DimmerConfig
from ..const import DEBUG_LOGGER
from ..utils import brightness_percent

if TYPE_CHECKING:
    from ..zone.controller import ZoneController


@dataclass(frozen=True)
class DimmerPlanEntry:
    entity_id: str
    target_pct: float | None = None


def plan_dimmer_sync(
    zone_pct: float,
    dimmer_configs: Sequence[DimmerConfig],
    *,
    source_entity_id: str | None = None,
) -> list[DimmerPlanEntry]:
    """Plan the commands that synchronize the zone's dimmers to one level."""

    plan = []
    for config in dimmer_configs:
        # Leave the source dimmer alone when the zone is turned off.
        if zone_pct != 0 or config.entity_id != source_entity_id:
            plan.append(
                DimmerPlanEntry(entity_id=config.entity_id, target_pct=zone_pct)
            )

    return plan


async def handle_dimmer_change(
    zone: ZoneController,
    entity_id: str,
    old_state: State | None,
    new_state: State,
    context: Context,
) -> None:
    """Interpret a dimmer state change and request the matching zone level."""

    config = zone.dimmer_by_entity[entity_id]
    dimmer_on = new_state.state == "on"
    turning_on = old_state is None or old_state.state != "on"
    if not dimmer_on:
        dimmer_pct = 0.0
    elif turning_on:
        dimmer_pct = config.turn_on_brightness
    else:
        dimmer_pct = brightness_percent(new_state)
        if dimmer_pct is None:
            dimmer_pct = config.turn_on_brightness

    if zone.debug_enabled:
        DEBUG_LOGGER.info(
            "[%s] DIMMER INPUT: entity=%s state=%s pct=%s",
            zone.zone_name,
            entity_id,
            new_state.state,
            dimmer_pct,
        )

    await zone.apply_zone_level(
        pct=dimmer_pct,
        context=context,
        source_entity_id=entity_id,
    )
