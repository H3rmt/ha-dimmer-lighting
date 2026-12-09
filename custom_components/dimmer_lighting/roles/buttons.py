"""Button input decisions and event handling for one zone."""

from __future__ import annotations

from typing import TYPE_CHECKING

from homeassistant.core import Context

from ..const import DEBUG_LOGGER
from ..utils import compare_brightness

if TYPE_CHECKING:
    from ..zone.controller import ZoneController


async def handle_button_event(
    zone: ZoneController,
    entity_id: str,
    event_type: str,
    context: Context,
) -> None:
    """Choose and apply the configured action for a button event."""
    config = zone.buttons_by_entity[entity_id]

    if zone.debug_enabled:
        DEBUG_LOGGER.info(
            "[%s] BUTTON INPUT: entity=%s state=%s event=%s",
            zone.zone_name,
            entity_id,
            event_type,
        )

    if event_type == config.hold_event_type:
        await zone.fade_off(context=context, source_entity_id=entity_id)
        return

    if event_type == config.click_event_type:
        target_pct = config.click_brightness
    else:
        target_pct = config.double_click_brightness

    # zone.target_pct < target_pct
    turn_up = compare_brightness(zone.target_pct, target_pct) == -1
    await zone.apply_zone_level(
        pct=target_pct if turn_up else 0.0, context=context, source_entity_id=entity_id
    )
