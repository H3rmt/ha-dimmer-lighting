"""Coordinate zone inputs with mapped lights for one zone.

This module owns the zone's shared state and is the only place that triggers
commands: input handlers (:mod:`dimmers`, :mod:`buttons`, and :mod:`switches`)
decide what the zone should do and request it here.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Iterable

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, State

from ..commands import (
    async_turn_off_entities,
    async_turn_on_entities,
)
from ..config import ButtonConfig, DimmerConfig, LightConfig, SwitchConfig
from ..const import (
    CONF_DEBUG,
    CONF_DIMMER_OFF_DELAY_SECONDS,
    DEBUG_LOGGER,
    DEFAULT_DIMMER_OFF_DELAY_SECONDS,
    SUBENTRY_BUTTON,
    SUBENTRY_DIMMER,
    SUBENTRY_LIGHT,
    SUBENTRY_SWITCH,
)
from ..roles.dimmers import DimmerSyncPlan, plan_dimmer_sync
from ..roles.lights import LightAction, LightPlanEntry, plan_light_actions
from ..roles.switches import SwitchSyncPlan, plan_switch_sync
from ..utils import brightness_percent

_MAX_INTERNAL_CONTEXTS = 128


class ZoneController:
    """Own one zone's state and execute the targets its inputs request.

    Input handlers produce a desired zone level (or a hold acknowledgement)
    and call the apply methods; this class snapshots entity states, asks the
    role modules for plans, and sends light, dimmer, and switch commands while
    holding the zone lock.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Parse this zone's role subentries and prepare shared state."""
        self.hass = hass
        self.entry = entry
        self.zone_name = entry.title
        self.debug_enabled = entry.options.get(CONF_DEBUG, False)
        self.dimmer_off_delay_seconds = entry.options.get(
            CONF_DIMMER_OFF_DELAY_SECONDS, DEFAULT_DIMMER_OFF_DELAY_SECONDS
        )

        self.dimmer_configs: list[DimmerConfig] = [
            DimmerConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_DIMMER)
        ]
        self.dimmer_entities = [config.entity_id for config in self.dimmer_configs]
        self.dimmer_by_entity: dict[str, DimmerConfig] = {
            config.entity_id: config for config in self.dimmer_configs
        }
        self.light_configs: list[LightConfig] = [
            LightConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_LIGHT)
        ]
        button_configs = [
            ButtonConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_BUTTON)
        ]
        self.buttons_by_entity: dict[str, ButtonConfig] = {
            config.entity_id: config for config in button_configs
        }
        self.switch_configs: list[SwitchConfig] = [
            SwitchConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_SWITCH)
        ]
        self.switch_entities = [config.entity_id for config in self.switch_configs]
        self.switch_by_entity: dict[str, SwitchConfig] = {
            config.entity_id: config for config in self.switch_configs
        }

        self.lock = asyncio.Lock()
        self._internal_contexts: deque[str] = deque()
        self._internal_context_ids: set[str] = set()
        self._pending_off_task: asyncio.Task[None] | None = None
        self._pending_dimmer_off_task: asyncio.Task[None] | None = None

    async def async_apply_zone_level(
        self,
        *,
        pct: float,
        only_brighten: bool,
        context: Context,
        transition: float | None = None,
        force_switch_on_entity_id: str | None = None,
    ) -> None:
        """Apply a desired zone level to mapped lights, then sync the dimmers.

        A zero level turns mapped lights off and keeps dimmers at 0% until the
        configured off delay expires; a zero-second delay leaves them on.
        The context is marked internal so service-call events are ignored.
        """
        if pct != 0:
            self.cancel_pending_dimmer_off()

        light_plan = plan_light_actions(
            self.light_configs,
            self._entity_states(config.entity_id for config in self.light_configs),
            pct,
            only_brighten=only_brighten,
            zone_name=self.zone_name,
        )
        dimmer_plan = plan_dimmer_sync(
            self.dimmer_configs,
            self._entity_states(self.dimmer_entities),
            pct,
        )
        switch_plan = plan_switch_sync(
            self.switch_configs,
            self._entity_states(self.switch_entities),
            zone_on=pct > 0,
            force_on_entity_id=force_switch_on_entity_id,
        )

        self.mark_internal_context(context)
        calls: list[Awaitable] = []
        calls += self._execute_light_plan(
            light_plan,
            dimmer_pct=pct,
            only_brighten=only_brighten,
            context=context,
            transition=transition,
        )
        calls += self._execute_dimmer_plan(
            dimmer_plan, context=context, transition=transition
        )
        calls += self._execute_switch_plan(switch_plan, context=context)
        # await actuall tasks
        await asyncio.gather(*calls)
        if pct == 0:
            self.schedule_delayed_dimmer_off(context)

    def _execute_light_plan(
        self,
        plan: list[LightPlanEntry],
        *,
        dimmer_pct: float,
        only_brighten: bool,
        context: Context,
        transition: float | None,
    ):
        """Send the planned light commands concurrently."""
        calls: list[Awaitable] = []
        for entry in plan:
            if self.debug_enabled:
                DEBUG_LOGGER.info(
                    "Zone %s light mapping: entity=%s dimmer=%s%% target=%s%% "
                    "increase_only=%s action=%s",
                    self.zone_name,
                    entry.entity_id,
                    dimmer_pct,
                    entry.target_pct,
                    only_brighten,
                    entry.action,
                )
            if entry.action is LightAction.TURN_OFF:
                calls.append(
                    async_turn_off_entities(
                        self.hass,
                        [entry.entity_id],
                        zone_name=self.zone_name,
                        context=context,
                        transition=transition,
                    )
                )
            elif entry.action is not LightAction.SKIP:
                calls.append(
                    async_turn_on_entities(
                        self.hass,
                        [entry.entity_id],
                        entry.target_pct if entry.target_pct else 0,
                        zone_name=self.zone_name,
                        context=context,
                        transition=transition,
                    )
                )
        return calls

    def _execute_dimmer_plan(
        self, plan: DimmerSyncPlan, *, context: Context, transition: float | None
    ) -> list[Awaitable]:
        """Send the planned dimmer synchronization commands."""
        if plan.turn_on:
            return [
                async_turn_on_entities(
                    self.hass,
                    list(plan.turn_on),
                    plan.turn_on_pct,
                    zone_name=self.zone_name,
                    context=context,
                    transition=transition,
                )
            ]
        return []

    def _execute_switch_plan(
        self, plan: SwitchSyncPlan, *, context: Context
    ) -> list[Awaitable]:
        """Send light-service commands for the configured switch lights."""
        calls: list[Awaitable] = []
        for config in plan.turn_on:
            calls.append(
                async_turn_on_entities(
                    self.hass,
                    [config.entity_id],
                    config.turn_on_brightness,
                    zone_name=self.zone_name,
                    context=context,
                )
            )
        if plan.turn_off:
            calls.append(
                async_turn_off_entities(
                    self.hass,
                    [config.entity_id for config in plan.turn_off],
                    zone_name=self.zone_name,
                    context=context,
                )
            )
        return calls

    def schedule_delayed_off(self, delay_seconds: float, context: Context) -> None:
        """Turn the zone off after a delay unless new zone activity cancels it."""
        self.cancel_pending_off()
        self._pending_off_task = self.entry.async_create_background_task(
            self.hass,
            self._async_delayed_off(delay_seconds, context),
            f"{self.zone_name} delayed off",
        )

    def schedule_delayed_dimmer_off(self, context: Context) -> None:
        """Turn dimmers off after the configured zero-level delay."""
        self.cancel_pending_dimmer_off()
        if self.dimmer_off_delay_seconds <= 0 or not self.dimmer_entities:
            return
        self._pending_dimmer_off_task = self.entry.async_create_background_task(
            self.hass,
            self._async_delayed_dimmer_off(self.dimmer_off_delay_seconds, context),
            f"{self.zone_name} delayed dimmer off",
        )

    async def _async_delayed_dimmer_off(
        self, delay_seconds: float, context: Context
    ) -> None:
        """Turn off dimmers still on at zero after the configured delay."""
        await asyncio.sleep(delay_seconds)
        async with self.lock:
            dimmers_to_turn_off = [
                entity_id
                for entity_id in self.dimmer_entities
                if (state := self.hass.states.get(entity_id)) is not None
                and state.state == "on"
            ]
            if not dimmers_to_turn_off:
                return
            self.mark_internal_context(context)
            await async_turn_off_entities(
                self.hass,
                dimmers_to_turn_off,
                zone_name=self.zone_name,
                context=context,
            )

    async def _async_delayed_off(self, delay_seconds: float, context: Context) -> None:
        """Turn the zone off after the delay unless a new input cancels it."""
        await asyncio.sleep(delay_seconds)
        async with self.lock:
            await self.async_apply_zone_level(
                pct=0.0, only_brighten=False, context=context
            )

    def cancel_pending_off(self) -> None:
        """Cancel scheduled zone and dimmer turn-offs before other activity."""
        if self._pending_off_task is not None and not self._pending_off_task.done():
            self._pending_off_task.cancel()
        self._pending_off_task = None
        self.cancel_pending_dimmer_off()

    def cancel_pending_dimmer_off(self) -> None:
        """Cancel the final dimmer turn-off when the zone becomes active."""
        if (
            self._pending_dimmer_off_task is not None
            and not self._pending_dimmer_off_task.done()
        ):
            self._pending_dimmer_off_task.cancel()
        self._pending_dimmer_off_task = None

    def active_zone_brightness(self) -> float:
        """Return the active dimmer level or a configured on-switch level."""
        for config in self.dimmer_configs:
            state = self.hass.states.get(config.entity_id)
            if state is None or state.state != "on":
                continue
            pct = brightness_percent(state)
            if pct is not None:
                return pct
        for config in self.switch_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state == "on":
                return config.turn_on_brightness
        return 0

    def _entity_states(self, entity_ids: Iterable[str]) -> dict[str, State | None]:
        """Snapshot the current states of the given entities."""
        return {entity_id: self.hass.states.get(entity_id) for entity_id in entity_ids}

    def mark_internal_context(self, context: Context) -> None:
        """Prevent state events from this zone's own service calls looping back."""
        if context.id in self._internal_context_ids:
            return
        if len(self._internal_contexts) >= _MAX_INTERNAL_CONTEXTS:
            self._internal_context_ids.discard(self._internal_contexts.popleft())
        self._internal_contexts.append(context.id)
        self._internal_context_ids.add(context.id)

    def is_internal_context(self, context: Context) -> bool:
        """Return whether a state event came from one of this zone's own calls."""
        return context.id in self._internal_context_ids
