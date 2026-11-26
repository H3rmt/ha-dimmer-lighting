"""Interpret button subentries and schedule their zone actions."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from homeassistant.core import Context

from .const import (
    BUTTON_TOGGLE_MARGIN_PCT,
    CONF_BUTTON_DOUBLE_BRIGHTNESS,
    CONF_BUTTON_EVENT_TYPE_CLICK,
    CONF_BUTTON_EVENT_TYPE_DOUBLE,
    CONF_BUTTON_EVENT_TYPE_HOLD,
    CONF_BUTTON_FADE_OUT_ON_HOLD,
    CONF_BUTTON_HOLD_DIM_AMOUNT,
    CONF_BUTTON_HOLD_OFF_DELAY_SECONDS,
    CONF_BUTTON_SINGLE_BRIGHTNESS,
)
from .hold_feedback import async_pulse_dimmers_for_hold
from .light_actions import brightness_percent

if TYPE_CHECKING:
    from .zone_controller import ZoneController

_LOGGER = logging.getLogger(__name__)
_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)


def should_turn_zone_off(
    active_brightnesses_pct: list[float], target_brightness_pct: float
) -> bool:
    """Toggle off when any active dimmer is at or above target minus 1%."""
    return any(
        current_pct >= target_brightness_pct - BUTTON_TOGGLE_MARGIN_PCT
        for current_pct in active_brightnesses_pct
    )


def hold_start_brightness_pct(
    click_brightness_pct: float, hold_dim_amount_pct: float
) -> float:
    """Calculate the temporary brightness used by the hold acknowledgement pulse."""
    return max(1.0, click_brightness_pct - hold_dim_amount_pct)


class ButtonController:
    """Apply click, double-click, and hold behavior within one zone."""

    def __init__(self, zone: ZoneController) -> None:
        """Initialize a controller for the parent zone."""
        self.zone = zone
        self._pending_hold_task: asyncio.Task[None] | None = None

    async def async_handle_event(
        self,
        button_entity: str,
        button: Mapping[str, Any],
        event_type: str,
        context: Context,
    ) -> None:
        """Choose the configured action for a button event."""
        if not self._recognized_event(button, event_type):
            return

        async with self.zone.lock:
            self._cancel_pending_hold()
            if not self.zone.dimmer_entities:
                _LOGGER.warning(
                    "Zone %s received %s from %s but has no configured dimmers",
                    self.zone.zone_name,
                    event_type,
                    button_entity,
                )
                return

            if event_type == button.get(CONF_BUTTON_EVENT_TYPE_HOLD, "hold"):
                await self._async_handle_hold(button_entity, button, context)
                return

            target_pct = float(
                button.get(
                    CONF_BUTTON_SINGLE_BRIGHTNESS
                    if event_type == button.get(CONF_BUTTON_EVENT_TYPE_CLICK, "click")
                    else CONF_BUTTON_DOUBLE_BRIGHTNESS,
                    20
                    if event_type == button.get(CONF_BUTTON_EVENT_TYPE_CLICK, "click")
                    else 80,
                )
            )
            active = self._active_dimmer_brightnesses()
            turn_off = should_turn_zone_off(list(active.values()), target_pct)

            if self.zone.debug_enabled:
                _DEBUG_LOGGER.info(
                    "Zone %s button decision: button=%s target=%s%% active=%s "
                    "margin=1%% action=%s",
                    self.zone.zone_name,
                    button_entity,
                    target_pct,
                    active,
                    "turn_off" if turn_off else "set_brightness",
                )

            await self.zone.async_apply_button_target(
                None if turn_off else target_pct,
                only_brighten=not turn_off,
                context=context,
            )

    async def _async_handle_hold(
        self,
        button_entity: str,
        button: Mapping[str, Any],
        context: Context,
    ) -> None:
        """Acknowledge the hold, then wait-to-off or fade off."""
        self.zone.mark_internal_context(context)
        hold_start_pct = hold_start_brightness_pct(
            float(button.get(CONF_BUTTON_SINGLE_BRIGHTNESS, 20)),
            float(button.get(CONF_BUTTON_HOLD_DIM_AMOUNT, 15)),
        )
        hold_delay = float(button.get(CONF_BUTTON_HOLD_OFF_DELAY_SECONDS, 30))
        fade_out = bool(button.get(CONF_BUTTON_FADE_OUT_ON_HOLD, False))

        await async_pulse_dimmers_for_hold(
            self.zone.hass,
            self.zone.dimmer_entities,
            hold_start_pct,
            zone_name=self.zone.zone_name,
            button_entity=button_entity,
            context=context,
            debug_enabled=self.zone.debug_enabled,
        )

        if fade_out:
            await self.zone.async_apply_button_hold_off(context, transition=hold_delay)
        elif hold_delay > 0:
            self._pending_hold_task = self.zone.entry.async_create_background_task(
                self.zone.hass,
                self._async_turn_off_after_delay(hold_delay, context),
                f"{self.zone.zone_name} hold-off",
            )
        else:
            await self.zone.async_apply_button_hold_off(context)

    async def _async_turn_off_after_delay(
        self, delay_seconds: float, context: Context
    ) -> None:
        """Turn off after the hold delay unless a new button event cancels it."""
        await asyncio.sleep(delay_seconds)
        async with self.zone.lock:
            await self.zone.async_apply_button_hold_off(context)

    def _active_dimmer_brightnesses(self) -> dict[str, float]:
        """Return brightness percentages for currently-on zone dimmers."""
        active: dict[str, float] = {}
        for entity_id in self.zone.dimmer_entities:
            state = self.zone.hass.states.get(entity_id)
            if state is None or state.state != "on":
                continue
            pct = brightness_percent(state)
            if pct is not None:
                active[entity_id] = pct
        return active

    @staticmethod
    def _recognized_event(button: Mapping[str, Any], event_type: str) -> bool:
        """Check the event against this button's configured event names."""
        return event_type in (
            button.get(CONF_BUTTON_EVENT_TYPE_CLICK, "click"),
            button.get(CONF_BUTTON_EVENT_TYPE_DOUBLE, "double_click"),
            button.get(CONF_BUTTON_EVENT_TYPE_HOLD, "hold"),
        )

    def _cancel_pending_hold(self) -> None:
        """Cancel the prior hold timer before processing another press."""
        if self._pending_hold_task is not None and not self._pending_hold_task.done():
            self._pending_hold_task.cancel()
        self._pending_hold_task = None
