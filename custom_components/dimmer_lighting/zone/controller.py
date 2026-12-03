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
from dataclasses import dataclass

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, State
from homeassistant.util.color import value_to_brightness

from ..commands import (
    async_turn_off_entities,
    async_turn_on_entities,
)
from ..config import ButtonConfig, DimmerConfig, LightConfig, SwitchConfig
from ..const import (
    CONF_DEBUG,
    CONF_DIMMER_OFF_DELAY_SECONDS,
    CONF_FADE_OFF_SECONDS,
    CONF_HOLD_DIM_AMOUNT,
    DEBUG_LOGGER,
    DEFAULT_DIMMER_OFF_DELAY_SECONDS,
    DEFAULT_FADE_OFF_SECONDS,
    DEFAULT_HOLD_DIM_AMOUNT,
    SUBENTRY_BUTTON,
    SUBENTRY_DIMMER,
    SUBENTRY_LIGHT,
    SUBENTRY_SWITCH,
)
from ..roles.dimmers import (
    DimmerSyncPlan,
    async_handle_dimmer_change,
    dimmer_level_pct,
    plan_dimmer_sync,
)
from ..roles.lights import LightAction, LightPlanEntry, plan_light_actions
from ..roles.switches import SwitchSyncPlan, plan_switch_sync

_MAX_INTERNAL_CONTEXTS = 128
# Fades apply at most one frame per second and light to limit service traffic.
_TRANSITION_STEP_SECONDS = 1.0


@dataclass(frozen=True)
class _TargetRequest:
    """One requested zone target waiting to be applied or faded."""

    revision: int
    target_pct: float
    context: Context
    force_switch_on_entity_id: str | None
    source_entity_id: str | None
    duration: float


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
        self.fade_off_seconds = float(
            entry.options.get(CONF_FADE_OFF_SECONDS, DEFAULT_FADE_OFF_SECONDS)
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
        self._pending_dimmer_off_task: asyncio.Task[None] | None = None
        self._target_revision = 0
        self._pending_target: _TargetRequest | None = None
        self._target_changed = asyncio.Event()
        self._target_worker: asyncio.Task[None] | None = None
        self._active_fade_revision: int | None = None
        self._fade_dimmer_levels: dict[str, float | None] = {}
        self._deferred_dimmer_events: dict[
            str, tuple[State | None, State | None, Context]
        ] = {}
        self._light_entity: LightEntity | None = None
        self.target_pct = self._initial_zone_brightness()
        self.applied_pct = self.target_pct

    def _initial_zone_brightness(self) -> float:
        """Start from the first configured dimmer or on switch, if available."""
        for config in self.dimmer_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state == "on":
                return dimmer_level_pct(config, state)
        for config in self.switch_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state == "on":
                return config.turn_on_brightness
        return 0.0

    @property
    def default_turn_on_brightness(self) -> float:
        """Configured fallback level for turning the zone on without brightness."""
        for config in self.dimmer_configs + self.switch_configs:
            return config.turn_on_brightness
        return 100.0

    def register_light_entity(self, entity: LightEntity) -> None:
        """Register the exposed zone light for applied-level updates."""
        self._light_entity = entity
        self._publish_applied_level()

    def restore_applied_level(self, pct: float) -> None:
        """Seed the zone level from the restored light state.

        Restored data is only a fallback for a restart that happened before
        device states were available: any readable dimmer or switch state
        wins, and an already-active zone is never overwritten.
        """
        if self._target_revision != 0:
            return
        for config in self.dimmer_configs + self.switch_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state not in {"unknown", "unavailable"}:
                return
        self.target_pct = pct
        self.applied_pct = pct

    def _publish_applied_level(self) -> None:
        """Update the zone light after an immediate change or fade step."""
        if self._light_entity is not None:
            is_on = self.applied_pct > 0
            self._light_entity._attr_is_on = is_on
            self._light_entity._attr_brightness = (
                value_to_brightness((1, 100), self.applied_pct) if is_on else None
            )
            self._light_entity._attr_color_mode = (
                ColorMode.BRIGHTNESS if is_on else None
            )
            self._light_entity.async_write_ha_state()

    def note_external_activity(self, context: Context) -> None:
        """Invalidate delayed actions as soon as a real input event arrives."""
        self._target_revision += 1
        self._pending_target = None
        self._target_changed.set()
        self.cancel_pending_dimmer_off()

    def defer_dimmer_change(
        self,
        entity_id: str,
        old_state: State | None,
        new_state: State | None,
        context: Context,
    ) -> bool:
        """Defer dimmer input handling while fade-off checks its own output.

        Comparing the current dimmer level at the next fade step allows a
        change that is reverted before that check to leave the fade intact.
        """
        if self._active_fade_revision is None:
            return False
        self._deferred_dimmer_events[entity_id] = (old_state, new_state, context)
        return True

    async def async_apply_zone_level(
        self,
        *,
        pct: float,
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
        self.cancel_pending_dimmer_off()

        duration = 0 if transition is None else max(0, transition)
        if duration <= 0:
            self._pending_target = None
            self._target_changed.set()
            async with self.lock:
                if revision != self._target_revision:
                    return
                await self._async_apply_zone_level_once(
                    pct=pct,
                    context=context,
                    force_switch_on_entity_id=force_switch_on_entity_id,
                    source_entity_id=source_entity_id,
                )
                self.applied_pct = pct
                self._publish_applied_level()
                if pct == 0:
                    self.schedule_delayed_dimmer_off(context, revision=revision)
            return

        self._pending_target = _TargetRequest(
            revision=revision,
            target_pct=pct,
            context=context,
            force_switch_on_entity_id=force_switch_on_entity_id,
            source_entity_id=source_entity_id,
            duration=float(duration),
        )
        self._target_changed.set()
        if self._target_worker is None or self._target_worker.done():
            self._target_worker = self.entry.async_create_background_task(
                self.hass,
                self._async_process_targets(),
                f"{self.zone_name} target worker",
            )

    async def async_fade_off(self, context: Context) -> None:
        """Acknowledge with a dip, then fade the zone continuously to off."""
        # A repeat hold during an in-progress fade-off sees target_pct already
        # at 0; acknowledge from the level actually applied to the lights so
        # the dip starts from real brightness instead of jumping straight to 3%.
        active = self.applied_pct
        await self.async_apply_zone_level(
            pct=max(3.0, active - self.hold_dim_amount),
            context=context,
        )
        await self.async_apply_zone_level(
            pct=0.0,
            context=context,
            transition=self.fade_off_seconds,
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

            start_pct = self.applied_pct
            delta = request.target_pct - start_pct
            is_fade_off = request.target_pct == 0 and request.duration > 0
            if is_fade_off:
                self._active_fade_revision = request.revision
                self._fade_dimmer_levels = self._current_dimmer_levels()
                self._deferred_dimmer_events.clear()

            if abs(delta) < 0.05:
                levels = [request.target_pct]
                interval = 0.0
                wait_before_first_step = False
            else:
                steps = max(1, math.ceil(request.duration / _TRANSITION_STEP_SECONDS))
                levels = [
                    start_pct + delta * (step / steps) ** 2
                    for step in range(1, steps + 1)
                ]
                # A fade shorter than one step has no intermediate frame; defer
                # its endpoint so it still spans the requested duration.
                wait_before_first_step = steps == 1
                interval = (
                    request.duration / (steps - 1) if steps > 1 else request.duration
                )

            completed = True
            for index, level in enumerate(levels):
                if wait_before_first_step or index > 0:
                    try:
                        await asyncio.wait_for(self._target_changed.wait(), interval)
                    except TimeoutError:
                        pass
                    else:
                        completed = False
                        break

                if request.revision != self._target_revision:
                    completed = False
                    break

                if is_fade_off and not self._fade_dimmer_levels_match():
                    completed = False
                    await self._apply_deferred_dimmer_change()
                    break
                if is_fade_off:
                    # The latest state, not the event history, determines
                    # whether the user has changed the dimmer since our last
                    # check. A change-and-revert therefore does not abort.
                    self._deferred_dimmer_events.clear()

                final_step = index == len(levels) - 1
                async with self.lock:
                    if request.revision != self._target_revision:
                        completed = False
                        break
                    await self._async_apply_zone_level_once(
                        pct=level,
                        context=request.context,
                        force_switch_on_entity_id=request.force_switch_on_entity_id,
                        source_entity_id=request.source_entity_id,
                        sync_dimmers=final_step,
                    )
                    self.applied_pct = level
                    self._publish_applied_level()

                if final_step:
                    break

                if request.revision != self._target_revision:
                    completed = False
                    break

            if (
                completed
                and request.revision == self._target_revision
                and request.target_pct == 0
            ):
                self.schedule_delayed_dimmer_off(
                    request.context, revision=request.revision
                )
            if is_fade_off:
                self._active_fade_revision = None
                self._fade_dimmer_levels.clear()
                self._deferred_dimmer_events.clear()

    def _current_dimmer_levels(self) -> dict[str, float | None]:
        """Snapshot each configured dimmer's current effective brightness."""
        levels: dict[str, float | None] = {}
        for config in getattr(self, "dimmer_configs", ()):
            state = self.hass.states.get(config.entity_id)
            if state is None or state.state in {"unknown", "unavailable"}:
                levels[config.entity_id] = None
            elif state.state != "on":
                levels[config.entity_id] = 0.0
            else:
                levels[config.entity_id] = dimmer_level_pct(config, state)
        return levels

    def _fade_dimmer_levels_match(self) -> bool:
        """Return whether dimmers still have the levels seen at the last step."""
        current = self._current_dimmer_levels()
        for entity_id, expected in self._fade_dimmer_levels.items():
            actual = current.get(entity_id)
            if expected is None:
                if actual is not None:
                    return False
            elif actual is None or abs(expected - actual) >= 0.05:
                return False
        return True

    async def _apply_deferred_dimmer_change(self) -> None:
        """Apply the latest external dimmer value after a fade detects a change."""
        current_levels = self._current_dimmer_levels()
        for entity_id, (old_state, _event_state, context) in reversed(
            list(self._deferred_dimmer_events.items())
        ):
            expected = self._fade_dimmer_levels.get(entity_id)
            current = current_levels.get(entity_id)
            if expected is None and current is None:
                continue
            if (
                expected is not None
                and current is not None
                and abs(expected - current) < 0.05
            ):
                continue
            new_state = self.hass.states.get(entity_id)
            self._active_fade_revision = None
            if new_state is not None:
                await async_handle_dimmer_change(
                    self, entity_id, old_state, new_state, context
                )
            return

    async def _async_apply_zone_level_once(
        self,
        *,
        pct: float,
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
            zone_name=self.zone_name,
        )
        dimmers_to_sync = [
            config
            for config in self.dimmer_configs
            if pct > 0 or config.entity_id != source_entity_id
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

        service_context = self._new_internal_context(context)
        calls: list[Awaitable] = self._execute_light_plan(
            light_plan,
            zone_pct=pct,
            context=service_context,
        )
        if sync_dimmers:
            calls += self._execute_dimmer_plan(dimmer_plan, context=service_context)
        calls += self._execute_switch_plan(switch_plan, context=service_context)
        await asyncio.gather(*calls)

    def _execute_light_plan(
        self,
        plan: list[LightPlanEntry],
        *,
        zone_pct: float,
        context: Context,
    ) -> list[Awaitable]:
        """Send the planned light commands concurrently."""
        calls: list[Awaitable] = []
        for entry in plan:
            if self.debug_enabled:
                DEBUG_LOGGER.info(
                    "Zone %s light mapping: entity=%s zone_target_pct=%s "
                    "light_target_pct=%s action=%s",
                    self.zone_name,
                    entry.entity_id,
                    zone_pct,
                    entry.target_pct,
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

    def schedule_delayed_dimmer_off(
        self, context: Context, *, revision: int | None = None
    ) -> None:
        """Turn dimmers off after the configured zero-level delay."""
        self.cancel_pending_dimmer_off()
        if self.dimmer_off_delay_seconds <= 0 or not self.dimmer_entities:
            return
        revision = self._target_revision if revision is None else revision
        self._pending_dimmer_off_task = self.entry.async_create_background_task(
            self.hass,
            self._async_delayed_dimmer_off(
                self.dimmer_off_delay_seconds,
                context,
                revision=revision,
            ),
            f"{self.zone_name} delayed dimmer off",
        )

    async def _async_delayed_dimmer_off(
        self,
        delay_seconds: float,
        context: Context,
        *,
        revision: int | None = None,
    ) -> None:
        """Turn off dimmers still on at zero after the configured delay."""
        await asyncio.sleep(delay_seconds)
        async with self.lock:
            if revision is not None and revision != self._target_revision:
                return
            if self.target_pct != 0:
                return
            dimmers_to_turn_off = [
                entity_id
                for entity_id in self.dimmer_entities
                if (state := self.hass.states.get(entity_id)) is not None
                and state.state == "on"
            ]
            if not dimmers_to_turn_off:
                return
            service_context = self._new_internal_context(context)
            await async_turn_off_entities(
                self.hass,
                dimmers_to_turn_off,
                zone_name=self.zone_name,
                context=service_context,
            )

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
        self.cancel_pending_dimmer_off()
        if self._target_worker is not None and not self._target_worker.done():
            self._target_worker.cancel()

    def active_zone_brightness(self) -> float:
        """Return the zone's requested target level for toggle decisions."""
        return self.target_pct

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

    def _new_internal_context(self, parent_context: Context) -> Context:
        """Create a service context without marking its triggering input internal."""
        context = Context(user_id=parent_context.user_id, parent_id=parent_context.id)
        self.mark_internal_context(context)
        return context

    def is_internal_context(self, context: Context) -> bool:
        """Return whether a state event came from one of this zone's own calls."""
        return context.id in self._internal_context_ids
