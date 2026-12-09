"""Per-light decisions and command planning for one zone."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from ..config import LightConfig
from .curves import calculate_light_brightness_pct

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class LightPlanEntry:
    entity_id: str
    target_pct: float | None = None


def plan_light_actions(
    zone_pct: float,
    light_configs: Sequence[LightConfig],
    *,
    zone_name: str,
) -> list[LightPlanEntry]:
    """Plan one entry per available light for a zone level change.

    Pure apart from logging invalid stored mappings. The plan contains an
    entry for every available light, including ``SKIP`` decisions, so callers
    can log the full decision; unavailable lights have no entry.
    """
    plan = []
    for config in light_configs:
        try:
            target_pct = (
                calculate_light_brightness_pct(
                    zone_pct,
                    range_start=config.range_start,
                    range_end=config.range_end,
                    curve=config.curve,
                    brightness_min_pct=config.brightness_min,
                    brightness_max_pct=config.brightness_max,
                )
                if zone_pct != 0
                else None
            )
            plan.append(
                LightPlanEntry(
                    entity_id=config.entity_id,
                    target_pct=target_pct,
                )
            )
        except ValueError:
            _LOGGER.exception(
                "Zone %s has invalid light mapping: entity=%s zone_target_pct=%s",
                zone_name,
                config.entity_id,
                zone_pct,
            )
            continue

    return plan
