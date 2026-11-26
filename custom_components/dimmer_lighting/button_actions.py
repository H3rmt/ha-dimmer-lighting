"""Button press decisions and hold timing for one Dimmer Lighting zone."""

import asyncio
import logging
from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant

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
from .light_actions import (
    async_pulse_dimmers_for_hold,
    async_turn_off_dimmers,
    async_turn_on_dimmers,
    brightness_percent,
)

_LOGGER = logging.getLogger(__name__)
_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)


def should_turn_zone_off(
    active_brightnesses_pct: list[float], target_brightness_pct: float
) -> bool:
    """Toggle the zone off when any active dimmer is at or above target - 1%."""
    return any(
        brightness_pct >= target_brightness_pct - BUTTON_TOGGLE_MARGIN_PCT
        for brightness_pct in active_brightnesses_pct
    )


def hold_start_brightness_pct(
    click_brightness_pct: float, hold_dim_amount_pct: float
) -> float:
    """Return the reduced brightness used for the hold acknowledgement pulse."""
    return max(1.0, click_brightness_pct - hold_dim_amount_pct)


class ButtonActions:
    """Apply the configured button behavior for one zone."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        dimmer_entities: list[str],
        zone_name: str,
        debug_enabled: bool,
    ) -> None:
        """Initialize button behavior and its hold timer."""
        self.hass = hass
        self.entry = entry
        self.dimmer_entities = dimmer_entities
        self.zone_name = zone_name
        self.debug_enabled = debug_enabled
        self._lock = asyncio.Lock()
        self._pending_hold_task: asyncio.Task[None] | None = None

    async def async_handle_event(
        self,
        button_entity: str,
        button_data: Mapping[str, Any],
        event_type: str,
        context: Context,
    ) -> None:
        """Handle one configured click, double-click, or hold event."""
        if event_type not in (
            button_data.get(CONF_BUTTON_EVENT_TYPE_CLICK, "click"),
            button_data.get(CONF_BUTTON_EVENT_TYPE_DOUBLE, "double_click"),
            button_data.get(CONF_BUTTON_EVENT_TYPE_HOLD, "hold"),
        ):
            return

        async with self._lock:
            self._cancel_pending_hold()

            if not self.dimmer_entities:
                _LOGGER.warning(
                    "Zone %s received %s from %s but has no configured dimmers",
                    self.zone_name,
                    event_type,
                    button_entity,
                )
                return

            if event_type == button_data.get(CONF_BUTTON_EVENT_TYPE_CLICK, "click"):
                await self._async_set_button_level(
                    button_entity,
                    button_data.get(CONF_BUTTON_SINGLE_BRIGHTNESS, 20),
                    context,
                )
                return

            if event_type == button_data.get(
                CONF_BUTTON_EVENT_TYPE_DOUBLE, "double_click"
            ):
                await self._async_set_button_level(
                    button_entity,
                    button_data.get(CONF_BUTTON_DOUBLE_BRIGHTNESS, 80),
                    context,
                )
                return

            await self._async_handle_hold(button_entity, button_data, context)

    async def _async_set_button_level(
        self,
        button_entity: str,
        target_brightness_pct: float,
        context: Context,
    ) -> None:
        """Toggle off near/above target, otherwise set the target level."""
        active_brightnesses: dict[str, float] = {}
        for entity_id in self.dimmer_entities:
            state = self.hass.states.get(entity_id)
            if state is None or state.state != "on":
                continue
            brightness_pct = brightness_percent(state)
            if brightness_pct is not None:
                active_brightnesses[entity_id] = brightness_pct

        turn_off = should_turn_zone_off(
            list(active_brightnesses.values()), target_brightness_pct
        )
        if self.debug_enabled:
            _DEBUG_LOGGER.info(
                "Zone %s button decision: button=%s target=%s%% active=%s margin=%s%% action=%s",
                self.zone_name,
                button_entity,
                target_brightness_pct,
                active_brightnesses,
                BUTTON_TOGGLE_MARGIN_PCT,
                "turn_off" if turn_off else "set_brightness",
            )

        if turn_off:
            await async_turn_off_dimmers(
                self.hass,
                self.dimmer_entities,
                zone_name=self.zone_name,
                context=context,
            )
            return

        await async_turn_on_dimmers(
            self.hass,
            self.dimmer_entities,
            target_brightness_pct,
            zone_name=self.zone_name,
            context=context,
        )

    async def _async_handle_hold(
        self,
        button_entity: str,
        button_data: Mapping[str, Any],
        context: Context,
    ) -> None:
        """Pulse the dimmers to acknowledge the hold, then apply its off mode."""
        click_brightness = button_data.get(CONF_BUTTON_SINGLE_BRIGHTNESS, 20)
        hold_dim_amount = button_data.get(CONF_BUTTON_HOLD_DIM_AMOUNT, 15)
        hold_start_pct = hold_start_brightness_pct(click_brightness, hold_dim_amount)
        hold_delay = button_data.get(CONF_BUTTON_HOLD_OFF_DELAY_SECONDS, 30)
        fade_out = button_data.get(CONF_BUTTON_FADE_OUT_ON_HOLD, False)

        await async_pulse_dimmers_for_hold(
            self.hass,
            self.dimmer_entities,
            hold_start_pct,
            zone_name=self.zone_name,
            button_entity=button_entity,
            context=context,
            debug_enabled=self.debug_enabled,
        )

        if fade_out:
            await async_turn_off_dimmers(
                self.hass,
                self.dimmer_entities,
                zone_name=self.zone_name,
                context=context,
                transition=hold_delay,
            )
        elif hold_delay > 0:
            self._pending_hold_task = self.entry.async_create_background_task(
                self.hass,
                self._async_turn_off_after_delay(hold_delay, context),
                f"{self.zone_name} hold-off",
            )
        else:
            await async_turn_off_dimmers(
                self.hass,
                self.dimmer_entities,
                zone_name=self.zone_name,
                context=context,
            )

    async def _async_turn_off_after_delay(
        self, delay_seconds: float, context: Context
    ) -> None:
        """Turn off after the wait unless another button event supersedes it."""
        await asyncio.sleep(delay_seconds)
        async with self._lock:
            await async_turn_off_dimmers(
                self.hass,
                self.dimmer_entities,
                zone_name=self.zone_name,
                context=context,
            )

    def _cancel_pending_hold(self) -> None:
        """Cancel a prior wait-to-off when a new button event arrives."""
        if self._pending_hold_task is not None and not self._pending_hold_task.done():
            self._pending_hold_task.cancel()
        self._pending_hold_task = None
