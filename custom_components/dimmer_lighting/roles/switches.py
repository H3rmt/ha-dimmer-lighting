"""Switch input handling and synchronization planning for one zone."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.core import Context, State

from ..config import SwitchConfig
from ..const import DEBUG_LOGGER

if TYPE_CHECKING:
    from ..zone.controller import ZoneController


@dataclass(frozen=True)
class SwitchPlanEntry:
    entity_id: str
    on: bool


def plan_switch_sync(
    zone_on: bool,
    switch_configs: Sequence[SwitchConfig],
) -> list[SwitchPlanEntry]:
    """Plan switch states from whether the zone has a positive level."""
    plan = []

    for config in switch_configs:
        plan.append(SwitchPlanEntry(entity_id=config.entity_id, on=zone_on))

    return plan


async def handle_switch_change(
    zone: ZoneController,
    entity_id: str,
    new_state: State,
    context: Context,
) -> None:
    """Interpret a switch transition as on-at-configured-level or zone-off."""

    config = zone.switch_by_entity[entity_id]
    zone_on = new_state.state == "on"
    pct = config.turn_on_brightness if zone_on else 0.0
    if zone.debug_enabled:
        DEBUG_LOGGER.info(
            "[%s] SWITCH INPUT: entity=%s state=%s pct=%s",
            zone.zone_name,
            entity_id,
            new_state.state,
            pct,
        )

    await zone.apply_zone_level(
        pct=pct,
        context=context,
        source_entity_id=entity_id,
    )
