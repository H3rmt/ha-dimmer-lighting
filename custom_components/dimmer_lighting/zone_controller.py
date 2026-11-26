"""Coordinate dimmer inputs with mapped lights for one zone."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import Context, HomeAssistant, State

from .button_controller import ButtonController
from .const import (
    CONF_DEBUG,
    CONF_DIMMER_TURN_ON_BRIGHTNESS,
    SUBENTRY_BUTTON,
    SUBENTRY_DIMMER,
    SUBENTRY_LIGHT,
)
from .light_actions import brightness_percent
from .light_mapping import async_apply_light_mappings, async_sync_dimmers

_DEBUG_LOGGER = logging.getLogger("custom_components.dimmer_lighting.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)
_MAX_INTERNAL_CONTEXTS = 128


class ZoneController:
    """Coordinate dimmer changes, light mappings, and zone members."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Cache this zone's role subentries and action helpers."""
        self.hass = hass
        self.entry = entry
        self.zone_name = entry.title
        self.debug_enabled = entry.options.get(CONF_DEBUG, False)
        self.dimmer_subentries: tuple[ConfigSubentry, ...] = tuple(
            entry.get_subentries_of_type(SUBENTRY_DIMMER)
        )
        self.dimmer_entities = [
            subentry.data[CONF_ENTITY_ID] for subentry in self.dimmer_subentries
        ]
        self.dimmer_by_entity: dict[str, Mapping[str, Any]] = {
            subentry.data[CONF_ENTITY_ID]: subentry.data
            for subentry in self.dimmer_subentries
        }
        self.light_configs = [
            subentry.data for subentry in entry.get_subentries_of_type(SUBENTRY_LIGHT)
        ]
        self.buttons_by_entity = {
            subentry.data[CONF_ENTITY_ID]: subentry.data
            for subentry in entry.get_subentries_of_type(SUBENTRY_BUTTON)
        }
        self.lock = asyncio.Lock()
        self._internal_contexts: deque[str] = deque()
        self._internal_context_ids: set[str] = set()
        self.button_controller = ButtonController(self)

    async def async_handle_dimmer_change(
        self,
        entity_id: str,
        old_state: State | None,
        new_state: State | None,
        context: Context,
    ) -> None:
        """Map a changed dimmer, then sync the zone dimmers to its level."""
        if new_state is None or new_state.state in {"unknown", "unavailable"}:
            return
        if self._is_internal_context(context):
            return

        async with self.lock:
            if self._is_internal_context(context):
                return

            dimmer_on = new_state.state == "on"
            dimmer_pct = (
                self._dimmer_brightness_pct(entity_id, new_state) if dimmer_on else 0.0
            )
            previous_pct = self._previous_brightness_pct(entity_id, old_state)
            only_brighten = dimmer_on and dimmer_pct >= previous_pct
            self.mark_internal_context(context)

            if self.debug_enabled:
                _DEBUG_LOGGER.info(
                    "Zone %s dimmer input: entity=%s level=%s%% increased=%s",
                    self.zone_name,
                    entity_id,
                    dimmer_pct,
                    only_brighten,
                )

            await self._async_apply_target(
                dimmer_pct=dimmer_pct,
                dimmer_on=dimmer_on,
                only_brighten=only_brighten,
                target_dimmer_pct=dimmer_pct if dimmer_on else None,
                context=context,
            )

    async def async_apply_button_target(
        self,
        target_pct: float | None,
        *,
        only_brighten: bool,
        context: Context,
    ) -> None:
        """Apply button-generated output changes before dimmer synchronization."""
        self.mark_internal_context(context)
        if target_pct is None:
            await self._async_apply_zone_off(context)
            return

        await self._async_apply_target(
            dimmer_pct=target_pct,
            dimmer_on=True,
            only_brighten=only_brighten,
            target_dimmer_pct=target_pct,
            context=context,
        )

    async def async_apply_button_hold_off(
        self,
        context: Context,
        *,
        transition: float | None = None,
    ) -> None:
        """Turn mapped lights off first, then sync all dimmers off."""
        self.mark_internal_context(context)
        await self._async_apply_zone_off(context, transition=transition)

    async def _async_apply_zone_off(
        self, context: Context, *, transition: float | None = None
    ) -> None:
        """Apply the all-off target in the required lights-then-dimmers order."""
        await self._async_apply_target(
            dimmer_pct=0,
            dimmer_on=False,
            only_brighten=False,
            target_dimmer_pct=None,
            context=context,
            transition=transition,
        )

    async def _async_apply_target(
        self,
        *,
        dimmer_pct: float,
        dimmer_on: bool,
        only_brighten: bool,
        target_dimmer_pct: float | None,
        context: Context,
        transition: float | None = None,
    ) -> None:
        """Send light commands before dimmer synchronization commands."""
        await async_apply_light_mappings(
            self.hass,
            self.light_configs,
            dimmer_pct,
            dimmer_on=dimmer_on,
            only_brighten=only_brighten,
            zone_name=self.zone_name,
            context=context,
            debug_enabled=self.debug_enabled,
            transition=transition,
        )
        await async_sync_dimmers(
            self.hass,
            self.dimmer_entities,
            target_dimmer_pct,
            zone_name=self.zone_name,
            context=context,
            transition=transition,
        )

    def _dimmer_brightness_pct(self, entity_id: str, state: State) -> float:
        """Use the per-dimmer fallback when an on-state has no brightness."""
        brightness_pct = brightness_percent(state)
        if brightness_pct is not None:
            return brightness_pct
        return float(
            self.dimmer_by_entity[entity_id].get(CONF_DIMMER_TURN_ON_BRIGHTNESS, 20)
        )

    def _previous_brightness_pct(self, entity_id: str, state: State | None) -> float:
        """Return the prior source level for increase-only light updates."""
        if state is None or state.state != "on":
            return 0.0
        brightness_pct = brightness_percent(state)
        if brightness_pct is not None:
            return brightness_pct
        return float(
            self.dimmer_by_entity[entity_id].get(CONF_DIMMER_TURN_ON_BRIGHTNESS, 20)
        )

    def mark_internal_context(self, context: Context) -> None:
        """Prevent state events from this zone's own service calls looping back."""
        if context.id in self._internal_context_ids:
            return
        if len(self._internal_contexts) >= _MAX_INTERNAL_CONTEXTS:
            self._internal_context_ids.discard(self._internal_contexts.popleft())
        self._internal_contexts.append(context.id)
        self._internal_context_ids.add(context.id)

    def _is_internal_context(self, context: Context) -> bool:
        """Return whether a state event came from one of this zone's own calls."""
        return context.id in self._internal_context_ids
