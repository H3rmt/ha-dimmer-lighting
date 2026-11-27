"""Button input decisions and event handling for one zone."""

from __future__ import annotations

import logging
from enum import StrEnum
from typing import TYPE_CHECKING

from homeassistant.core import Context

from ..config import ButtonConfig
from ..const import BRIGHTNESS_TOLERANCE_PCT, DEBUG_LOGGER

if TYPE_CHECKING:
    from ..zone.controller import ZoneController

_LOGGER = logging.getLogger(__name__)


class HoldOffMode(StrEnum):
    """How a hold ends the zone after its acknowledgement pulse."""

    FADE = "fade"
    DELAYED = "delayed"
    IMMEDIATE = "immediate"


def should_turn_zone_off(
    active_brightnesses_pct: float, target_brightness_pct: float
) -> bool:
    """Toggle off when any active dimmer is at or above target minus 1%."""
    return active_brightnesses_pct >= (target_brightness_pct - BRIGHTNESS_TOLERANCE_PCT)


def is_recognized_event(button: ButtonConfig, event_type: str) -> bool:
    """Check the event against this button's configured event names."""
    return event_type in (
        button.click_event_type,
        button.double_click_event_type,
        button.hold_event_type,
    )


def decide_hold_off_mode(
    fade_out_on_hold: bool, hold_off_delay_seconds: float
) -> HoldOffMode:
    """Choose how the hold ends the zone: fade now, off after a delay, or off now."""
    if fade_out_on_hold:
        return HoldOffMode.FADE
    return HoldOffMode.DELAYED


async def async_handle_button_event(
    zone: ZoneController,
    button: ButtonConfig,
    button_entity: str,
    event_type: str,
    context: Context,
) -> None:
    """Choose and apply the configured action for a button event."""
    async with zone.lock:
        zone.cancel_pending_off()
        if not zone.dimmer_configs:
            _LOGGER.warning(
                "Zone %s received %s from %s but has no configured dimmers",
                zone.zone_name,
                event_type,
                button_entity,
            )
            return

        if event_type == button.hold_event_type:
            await _async_handle_hold(zone, button, button_entity, context)
            return

        if event_type == button.click_event_type:
            target_pct = button.click_brightness
        else:
            target_pct = button.double_click_brightness

        active = zone.active_dimmer_brightnesses()
        turn_off = should_turn_zone_off(active, target_pct)

        if zone.debug_enabled:
            DEBUG_LOGGER.info(
                "Zone %s button decision: button=%s target=%s%% active=%s "
                "margin=%d%% action=%s",
                zone.zone_name,
                button_entity,
                target_pct,
                BRIGHTNESS_TOLERANCE_PCT,
                active,
                "turn_off" if turn_off else "set_brightness",
            )

        await zone.async_apply_zone_level(
            None if turn_off else target_pct,
            only_brighten=not turn_off,
            context=context,
        )


async def _async_handle_hold(
    zone: ZoneController,
    button: ButtonConfig,
    button_entity: str,
    context: Context,
) -> None:
    """Acknowledge the hold, then wait-to-off or fade off."""
    zone.mark_internal_context(context)

    active = zone.active_dimmer_brightnesses()
    # dim by 7 degres to indicate the hold was registered
    await zone.async_apply_zone_level(
        max(3.0, active - 7),
        only_brighten=False,
        context=context,
    )

    if button.fade_out_on_hold:
        await zone.async_apply_zone_level(
            None,
            only_brighten=False,
            context=context,
            transition=button.hold_off_delay_seconds,
        )
    else:
        zone.schedule_delayed_off(button.hold_off_delay_seconds, context)
