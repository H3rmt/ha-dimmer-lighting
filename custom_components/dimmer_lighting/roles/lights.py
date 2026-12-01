"""Per-light decisions and command planning for one zone."""

from __future__ import annotations

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum

from homeassistant.core import State

from ..config import LightConfig
from ..const import BRIGHTNESS_TOLERANCE_PCT
from ..utils import brightness_percent
from .curves import calculate_light_brightness_pct

_LOGGER = logging.getLogger(__name__)


class LightAction(StrEnum):
    """What should be done to one light for a zone level change."""

    SKIP = "skip"
    TURN_OFF = "turn_off"
    TURN_ON = "turn_on"
    SET_BRIGHTNESS = "set_brightness"


@dataclass(frozen=True)
class LightPlanEntry:
    """The decision for one light for one zone level change."""

    entity_id: str
    action: LightAction
    target_pct: float | None = None


def plan_light_actions(
    light_configs: Sequence[LightConfig],
    states: Mapping[str, State | None],
    zone_pct: float,
    *,
    only_brighten: bool,
    zone_name: str,
) -> list[LightPlanEntry]:
    """Plan one entry per available light for a zone level change.

    Pure apart from logging invalid stored mappings. The plan contains an
    entry for every available light, including ``SKIP`` decisions, so callers
    can log the full decision; unavailable lights have no entry.
    """
    plan = []
    for config in light_configs:
        state = states.get(config.entity_id)
        if state is None or state.state in {"unknown", "unavailable"}:
            continue
        try:
            target_pct = calculate_light_brightness_pct(
                zone_pct,
                range_start=config.range_start,
                range_end=config.range_end,
                curve=config.curve,
                brightness_min_pct=config.brightness_min,
                brightness_max_pct=config.brightness_max,
            )
        except ValueError:
            _LOGGER.exception(
                "Zone %s has invalid light mapping: entity=%s zone_target_pct=%s",
                zone_name,
                config.entity_id,
                zone_pct,
            )
            continue

        plan.append(
            LightPlanEntry(
                entity_id=config.entity_id,
                action=decide_light_action(
                    state_on=state.state == "on",
                    current_pct=brightness_percent(state),
                    target_pct=target_pct,
                    only_brighten=only_brighten,
                ),
                target_pct=target_pct,
            )
        )
    return plan


def decide_light_action(
    *,
    state_on: bool,
    current_pct: float | None,
    target_pct: float | None,
    only_brighten: bool,
) -> LightAction:
    """Choose one light's action from the zone policy.

    Pure: ``target_pct`` is the mapped output for the current dimmer level
    (``None`` when the light should be off), and ``only_brighten`` is the
    increase-only policy for this change.
    """
    if target_pct is None:
        if state_on and not only_brighten:
            return LightAction.TURN_OFF
        return LightAction.SKIP

    if not state_on or current_pct is None:
        return LightAction.TURN_ON

    if only_brighten:
        # increase
        if target_pct > current_pct + BRIGHTNESS_TOLERANCE_PCT:
            return LightAction.SET_BRIGHTNESS
        return LightAction.SKIP

    # decrease
    if abs(target_pct - current_pct) > BRIGHTNESS_TOLERANCE_PCT:
        return LightAction.SET_BRIGHTNESS
    return LightAction.SKIP
