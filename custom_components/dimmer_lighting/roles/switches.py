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
class SwitchSyncPlan:
    """Switch commands that make the zone switches match its active state."""

    turn_on: tuple[SwitchConfig, ...] = ()
    turn_off: tuple[SwitchConfig, ...] = ()


def plan_switch_sync(
    switch_configs: Sequence[SwitchConfig],
    states: Mapping[str, State | None],
    *,
    zone_on: bool,
    force_on_entity_id: str | None = None,
) -> SwitchSyncPlan:
    """Plan switch states from whether the zone has a positive level."""
    turn_on: list[SwitchConfig] = []
    turn_off: list[SwitchConfig] = []
    for config in switch_configs:
        state = states.get(config.entity_id)
        if state is None or state.state in {"unknown", "unavailable"}:
            continue
        if zone_on and (state.state != "on" or config.entity_id == force_on_entity_id):
            turn_on.append(config)
        elif not zone_on and state.state != "off":
            turn_off.append(config)

    return SwitchSyncPlan(tuple(turn_on), tuple(turn_off))


async def async_handle_switch_change(
    zone: ZoneController,
    entity_id: str,
    old_state: State | None,
    new_state: State | None,
    context: Context,
) -> None:
    """Interpret a switch transition as on-at-configured-level or zone-off."""
    if new_state is None or new_state.state not in {"on", "off"}:
        return
    if old_state is not None and old_state.state == new_state.state:
        return
    if zone.is_internal_context(context):
        return

    async with zone.lock:
        if zone.is_internal_context(context):
            return

        zone.cancel_pending_off()
        config = zone.switch_by_entity[entity_id]
        zone_on = new_state.state == "on"
        pct = config.turn_on_brightness if zone_on else 0.0

        if zone.debug_enabled:
            DEBUG_LOGGER.info(
                "Zone %s switch input: entity=%s state=%s level=%s%%",
                zone.zone_name,
                entity_id,
                new_state.state,
                pct,
            )

        if zone_on:
            await zone.async_apply_zone_level(
                pct=pct,
                only_brighten=True,
                context=context,
                force_switch_on_entity_id=entity_id,
            )
        else:
            await zone.async_apply_zone_level(
                pct=pct,
                only_brighten=zone_on,
                context=context,
            )
