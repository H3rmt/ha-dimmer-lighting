"""Coordinate zone inputs with mapped lights for one zone.

This module owns the zone's shared state and is the only place that triggers
commands: input handlers (:mod:`dimmers`, :mod:`buttons`, and :mod:`switches`)
decide what the zone should do and request it here.
"""

from __future__ import annotations

import asyncio
import math
from collections import deque
from collections.abc import Awaitable, Iterable

from homeassistant.components.number import NumberEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, State

from ..commands import (
    async_turn_off_entities,
    async_turn_on_entities,
)
from ..config import ButtonConfig, DimmerConfig, LightConfig, SwitchConfig
from ..const import (
    CONF_DEBUG,
    CONF_DELAYED_OFF_SECONDS,
    CONF_DIMMER_OFF_DELAY_SECONDS,
    CONF_HOLD_DIM_AMOUNT,
    CONF_TRANSITION_DURATION_SECONDS,
    DEFAULT_DELAYED_OFF_SECONDS,
    DEBUG_LOGGER,
    DEFAULT_DIMMER_OFF_DELAY_SECONDS,
    DEFAULT_HOLD_DIM_AMOUNT,
    DEFAULT_TRANSITION_DURATION_SECONDS,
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
_TRANSITION_STEP_SECONDS = 0.25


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
        self.transition_duration_seconds = float(
            entry.options.get(
                CONF_TRANSITION_DURATION_SECONDS,
                DEFAULT_TRANSITION_DURATION_SECONDS,
            )
        )
        self.delayed_off_seconds = float(
            entry.options.get(CONF_DELAYED_OFF_SECONDS, DEFAULT_DELAYED_OFF_SECONDS)
        )
        self.hold_dim_amount = float(
            entry.options.get(CONF_HOLD_DIM_AMOUNT, DEFAULT_HOLD_DIM_AMOUNT)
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
        self._target_revision = 0
        self._activity_revision = 0
        self._pending_target: (
            tuple[int, float, Context, str | None, str | None, float] | None
        ) = None
        self._target_changed = asyncio.Event()
        self._target_worker: asyncio.Task[None] | None = None
        self._number_entity: NumberEntity | None = None
        self.target_pct = self._initial_zone_brightness()
        self.applied_pct = self.target_pct

    def _initial_zone_brightness(self) -> float:
        """Start from the first configured dimmer or on switch, if available."""
        for config in self.dimmer_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state == "on":
                pct = brightness_percent(state)
                if pct is not None:
                    return pct
        for config in self.switch_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state == "on":
                return config.turn_on_brightness
        return 0.0

    def register_number_entity(self, entity: NumberEntity) -> None:
        """Register the exposed zone-level entity for applied-level updates."""
        self._number_entity = entity
        entity._attr_native_value = round(self.applied_pct, 1)
        entity.async_write_ha_state()

    def _publish_applied_level(self) -> None:
        """Update the number entity after an immediate change or fade step."""
        if self._number_entity is not None:
            self._number_entity._attr_native_value = round(self.applied_pct, 1)
            self._number_entity.async_write_ha_state()

    def note_external_activity(self, context: Context) -> None:
        """Invalidate delayed actions as soon as a real input event arrives."""
        if self.is_internal_context(context):
            return
        self._activity_revision += 1
        self._target_revision += 1
        self._pending_target = None
        self._target_changed.set()
        self.cancel_pending_off()

    async def async_apply_zone_level(
        self,
        *,
        pct: float,
        only_brighten: bool,
        context: Context,
        transition: float | None = None,
        force_switch_on_entity_id: str | None = None,
        source_entity_id: str | None = None,
    ) -> None:
        """Set the zone target and reconcile it, optionally fading in software.

        Pending target requests are coalesced: only the newest target not yet
        being applied is retained. A new request advances a revision so an
        older fade or delayed action cannot continue afterward.
        """
        pct = min(100.0, max(0.0, float(pct)))
        self._target_revision += 1
        revision = self._target_revision
        self.target_pct = pct
        self.cancel_pending_off()

        duration = (
            self.transition_duration_seconds
            if transition is None
            else max(0, transition)
        )
        if duration <= 0:
            self._pending_target = None
            self._target_changed.set()
            async with self.lock:
                if revision != self._target_revision:
                    return
                await self._async_apply_zone_level_once(
                    pct=pct,
                    only_brighten=only_brighten,
                    context=context,
                    force_switch_on_entity_id=force_switch_on_entity_id,
                    source_entity_id=source_entity_id,
                )
                self.applied_pct = pct
                self._publish_applied_level()
                if pct == 0:
                    self.schedule_delayed_dimmer_off(context, revision=revision)
            return

        self._pending_target = (
            revision,
            pct,
            context,
            force_switch_on_entity_id,
            source_entity_id,
            float(duration),
        )
        self._target_changed.set()
        if self._target_worker is None or self._target_worker.done():
            self._target_worker = self.entry.async_create_background_task(
                self.hass,
                self._async_process_targets(),
                f"{self.zone_name} target worker",
            )

    async def _async_process_targets(self) -> None:
        """Apply the newest requested target, fading without blocking inputs."""
        while True:
            await self._target_changed.wait()
            self._target_changed.clear()
            request = self._pending_target
            self._pending_target = None
            if request is None:
                continue

            (
                revision,
                target_pct,
                context,
                force_switch_on_entity_id,
                source_entity_id,
                duration,
            ) = request
            start_pct = self.applied_pct
            delta = target_pct - start_pct

            if abs(delta) < 0.05:
                levels = [target_pct]
            else:
                steps = max(1, math.ceil(duration / _TRANSITION_STEP_SECONDS))
                levels = [
                    start_pct + delta * step / steps for step in range(1, steps + 1)
                ]

            completed = True
            for index, level in enumerate(levels):
                if revision != self._target_revision:
                    completed = False
                    break

                if abs(delta) >= 0.05:
                    interval = duration / len(levels)
                    try:
                        await asyncio.wait_for(self._target_changed.wait(), interval)
                    except TimeoutError:
                        pass
                    else:
                        completed = False
                        break

                if revision != self._target_revision:
                    completed = False
                    break

                async with self.lock:
                    if revision != self._target_revision:
                        completed = False
                        break
                    final_step = index == len(levels) - 1
                    await self._async_apply_zone_level_once(
                        pct=level,
                        only_brighten=False,
                        context=context,
                        force_switch_on_entity_id=force_switch_on_entity_id,
                        source_entity_id=source_entity_id,
                        sync_dimmers=final_step,
                    )
                    self.applied_pct = level
                    self._publish_applied_level()

            if completed and revision == self._target_revision and target_pct == 0:
                self.schedule_delayed_dimmer_off(context, revision=revision)

    async def _async_apply_zone_level_once(
        self,
        *,
        pct: float,
        only_brighten: bool,
        context: Context,
        force_switch_on_entity_id: str | None = None,
        source_entity_id: str | None = None,
        sync_dimmers: bool = True,
    ) -> None:
        """Apply one zone level frame to lights and, at the endpoint, dimmers."""
        light_plan = plan_light_actions(
            self.light_configs,
            self._entity_states(config.entity_id for config in self.light_configs),
            pct,
            only_brighten=only_brighten,
            zone_name=self.zone_name,
        )
        dimmers_to_sync = [
            config
            for config in self.dimmer_configs
            if config.entity_id != source_entity_id
        ]
        dimmer_plan = plan_dimmer_sync(
            dimmers_to_sync,
            self._entity_states(config.entity_id for config in dimmers_to_sync),
            pct,
        )
        switch_plan = plan_switch_sync(
            self.switch_configs,
            self._entity_states(self.switch_entities),
            zone_on=pct > 0,
            force_on_entity_id=force_switch_on_entity_id,
        )

        self.mark_internal_context(context)
        calls: list[Awaitable] = self._execute_light_plan(
            light_plan,
            dimmer_pct=pct,
            only_brighten=only_brighten,
            context=context,
        )
        if sync_dimmers:
            calls += self._execute_dimmer_plan(dimmer_plan, context=context)
        calls += self._execute_switch_plan(switch_plan, context=context)
        await asyncio.gather(*calls)

    def _execute_light_plan(
        self,
        plan: list[LightPlanEntry],
        *,
        dimmer_pct: float,
        only_brighten: bool,
        context: Context,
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
                    )
                )
        return calls

    def _execute_dimmer_plan(
        self, plan: DimmerSyncPlan, *, context: Context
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
        self._activity_revision += 1
        self._target_revision += 1
        self._pending_target = None
        self._target_changed.set()
        activity_revision = self._activity_revision
        target_revision = self._target_revision
        self._pending_off_task = self.entry.async_create_background_task(
            self.hass,
            self._async_delayed_off(
                delay_seconds,
                context,
                activity_revision=activity_revision,
                target_revision=target_revision,
            ),
            f"{self.zone_name} delayed off",
        )

    def schedule_delayed_dimmer_off(
        self, context: Context, *, revision: int | None = None
    ) -> None:
        """Turn dimmers off after the configured zero-level delay."""
        self.cancel_pending_dimmer_off()
        if self.dimmer_off_delay_seconds <= 0 or not self.dimmer_entities:
            return
        revision = self._target_revision if revision is None else revision
        activity_revision = self._activity_revision
        self._pending_dimmer_off_task = self.entry.async_create_background_task(
            self.hass,
            self._async_delayed_dimmer_off(
                self.dimmer_off_delay_seconds,
                context,
                revision=revision,
                activity_revision=activity_revision,
            ),
            f"{self.zone_name} delayed dimmer off",
        )

    async def _async_delayed_dimmer_off(
        self,
        delay_seconds: float,
        context: Context,
        *,
        revision: int | None = None,
        activity_revision: int | None = None,
    ) -> None:
        """Turn off dimmers still on at zero after the configured delay."""
        await asyncio.sleep(delay_seconds)
        async with self.lock:
            if revision is not None and revision != self._target_revision:
                return
            if (
                activity_revision is not None
                and activity_revision != self._activity_revision
            ):
                return
            if getattr(self, "target_pct", 0) != 0:
                return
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

    async def _async_delayed_off(
        self,
        delay_seconds: float,
        context: Context,
        *,
        activity_revision: int | None = None,
        target_revision: int | None = None,
    ) -> None:
        """Turn the zone off after the delay unless a new input cancels it."""
        await asyncio.sleep(delay_seconds)
        if (
            activity_revision is not None
            and activity_revision != self._activity_revision
        ):
            return
        if target_revision is not None and target_revision != self._target_revision:
            return
        if self._pending_off_task is asyncio.current_task():
            self._pending_off_task = None
        await self.async_apply_zone_level(pct=0.0, only_brighten=False, context=context)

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

    def shutdown(self) -> None:
        """Cancel zone timers and the target worker during entry unload."""
        self.cancel_pending_off()
        if self._target_worker is not None and not self._target_worker.done():
            self._target_worker.cancel()

    def active_zone_brightness(self) -> float:
        """Return the active dimmer level or a configured on-switch level."""
        if hasattr(self, "target_pct"):
            return self.target_pct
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
