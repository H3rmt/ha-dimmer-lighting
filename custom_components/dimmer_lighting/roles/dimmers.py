"""Dimmer input interpretation and synchronization planning for one zone."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from homeassistant.core import Context, State

from ..config import DimmerConfig
from ..const import BRIGHTNESS_TOLERANCE_PCT, DEBUG_LOGGER
from ..utils import brightness_percent

if TYPE_CHECKING:
    from ..zone.controller import ZoneController


def dimmer_level_pct(config: DimmerConfig, state: State) -> float:
    """Current level of an on dimmer, using its fallback when brightness is missing."""
    pct = brightness_percent(state)
    if pct is not None:
        return pct
    return config.turn_on_brightness


def previous_level_pct(config: DimmerConfig, state: State | None) -> float:
    """Prior level of a dimmer for increase-only decisions; 0 when it was not on."""
    if state is None or state.state != "on":
        return 0.0
    return dimmer_level_pct(config, state)


@dataclass(frozen=True)
class DimmerSyncPlan:
    """Dimmer commands that make every zone dimmer show one level."""

    turn_on: tuple[str, ...] = ()
    turn_on_pct: float | None = None
    turn_off: tuple[str, ...] = ()


def plan_dimmer_sync(
    dimmer_configs: Sequence[DimmerConfig],
    states: Mapping[str, State | None],
    target_pct: float | None,
) -> DimmerSyncPlan:
    """Plan the commands that synchronize the zone's dimmers to one level.

    Pure. ``target_pct=None`` plans turning every currently-on dimmer off.
    """
    if target_pct is None:
        turn_off = tuple(
            config.entity_id
            for config in dimmer_configs
            if (state := states.get(config.entity_id)) is not None
            and state.state == "on"
        )
        return DimmerSyncPlan(turn_off=turn_off)

    turn_on = tuple(
        config.entity_id
        for config in dimmer_configs
        if _needs_sync(states.get(config.entity_id), target_pct)
    )
    return DimmerSyncPlan(turn_on=turn_on, turn_on_pct=target_pct)


def _needs_sync(state: State | None, target_pct: float) -> bool:
    """Return whether one dimmer must be commanded to reach the target level."""
    if state is None or state.state in {"unknown", "unavailable"}:
        return False
    current_pct = brightness_percent(state)
    return (
        state.state != "on"
        or current_pct is None
        or abs(current_pct - target_pct) > BRIGHTNESS_TOLERANCE_PCT
    )


async def async_handle_dimmer_change(
    zone: ZoneController,
    entity_id: str,
    old_state: State | None,
    new_state: State | None,
    context: Context,
) -> None:
    """Interpret a dimmer state change and request the matching zone level."""
    if new_state is None or new_state.state in {"unknown", "unavailable"}:
        return
    if zone.is_internal_context(context):
        return

    async with zone.lock:
        if zone.is_internal_context(context):
            return

        # A user moving a dimmer overrides a pending zone turn-off.
        zone.cancel_pending_off()

        config = zone.dimmer_by_entity[entity_id]
        dimmer_on = new_state.state == "on"
        dimmer_pct = dimmer_level_pct(config, new_state) if dimmer_on else 0.0
        previous_pct = previous_level_pct(config, old_state)
        only_brighten = dimmer_on and dimmer_pct >= previous_pct

        if zone.debug_enabled:
            DEBUG_LOGGER.info(
                "Zone %s dimmer input: entity=%s level=%s%% increased=%s",
                zone.zone_name,
                entity_id,
                dimmer_pct,
                only_brighten,
            )

        await zone.async_apply_zone_level(
            dimmer_pct if dimmer_on else None,
            only_brighten=only_brighten,
            context=context,
        )
