"""Coordinate zone inputs with mapped lights for one zone.

This module owns the zone's shared state and is the only place that triggers
commands: input handlers (:mod:`dimmers`, :mod:`buttons`, and :mod:`switches`)
decide what the zone should do and request it here.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from dataclasses import dataclass
import time

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, State
from homeassistant.util.color import value_to_brightness

from ..config import ButtonConfig, DimmerConfig, LightConfig, SwitchConfig
from ..const import (
    CONF_DEBUG,
    CONF_DEBUG_IGNORED_EVENTS,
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
from ..roles.dimmers import DimmerPlanEntry, plan_dimmer_sync
from ..roles.lights import (
    calculate_light_brightness_pct,
    plan_light_actions,
)
from ..roles.switches import plan_switch_sync
from ..utils import (
    brightness_percent,
    cancel_task,
    compare_brightness,
)
from ..zone.executer import Executor


@dataclass(frozen=True)
class _ExpectedDimmerUpdate:
    target_pct: float | None
    context_id: str
    expires_at: float


_DIMMER_UPDATE_TTL_SECONDS = 10.0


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

        # --- config options
        self.debug_enabled = entry.options.get(CONF_DEBUG, False)
        self.debug_ignored_events = entry.options.get(CONF_DEBUG_IGNORED_EVENTS, False)
        self.dimmer_off_delay_seconds = entry.options.get(
            CONF_DIMMER_OFF_DELAY_SECONDS, DEFAULT_DIMMER_OFF_DELAY_SECONDS
        )
        self.fade_off_seconds = int(
            entry.options.get(CONF_FADE_OFF_SECONDS, DEFAULT_FADE_OFF_SECONDS)
        )
        self.hold_dim_amount = float(
            entry.options.get(CONF_HOLD_DIM_AMOUNT, DEFAULT_HOLD_DIM_AMOUNT)
        )

        # --- lights
        self.light_configs: list[LightConfig] = [
            LightConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_LIGHT)
        ]

        # --- dimmers
        self.dimmer_configs: list[DimmerConfig] = [
            DimmerConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_DIMMER)
        ]
        self.dimmer_by_entity: dict[str, DimmerConfig] = {
            config.entity_id: config for config in self.dimmer_configs
        }

        # --- buttons
        self.button_configs = [
            ButtonConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_BUTTON)
        ]
        self.buttons_by_entity: dict[str, ButtonConfig] = {
            config.entity_id: config for config in self.button_configs
        }

        # --- switches
        self.switch_configs: list[SwitchConfig] = [
            SwitchConfig.from_subentry(subentry.data)
            for subentry in entry.get_subentries_of_type(SUBENTRY_SWITCH)
        ]
        self.switch_by_entity: dict[str, SwitchConfig] = {
            config.entity_id: config for config in self.switch_configs
        }

        self.zone_brightness = 0.0
        self.set_zone_level_lock = asyncio.Lock()
        self._apply_revision = 0

        self._light_entity: LightEntity | None = None

        self._pending_dimmer_off_task: asyncio.Task[None] | None = None
        self._pending_fade_off_task: asyncio.Task[None] | None = None
        self._expected_dimmer_updates: dict[str, list[_ExpectedDimmerUpdate]] = {}

        self.executor = Executor(
            debug_enabled=self.debug_enabled,
            zone_name=self.zone_name,
            hass=self.hass,
        )

    def restore_applied_level(self, pct: float | None) -> None:
        """Seed the zone level from the restored light state.

        Restored data is only a fallback for a restart that happened before
        device states were available: any readable dimmer or switch state
        wins, and an already-active zone is never overwritten.
        """
        if pct is None:
            pct = self._initial_zone_brightness()
        else:
            DEBUG_LOGGER.info(
                "[%s] restored from light entity: %.0f%%", self.zone_name, pct
            )

        self.zone_brightness = pct

    def _initial_zone_brightness(self) -> float:
        """Start from the first configured dimmer or on switch, if available."""
        for config in self.dimmer_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state == "on":
                perc = brightness_percent(state)
                if perc is not None:
                    DEBUG_LOGGER.info(
                        "[%s] restored from %s: %.1f%%",
                        self.zone_name,
                        config.entity_id,
                        perc,
                    )
                    return perc
        for config in self.switch_configs:
            state = self.hass.states.get(config.entity_id)
            if state is not None and state.state == "on":
                DEBUG_LOGGER.info(
                    "[%s] restored from %s: 100%%", self.zone_name, config.entity_id
                )
                return 100.0
        DEBUG_LOGGER.info("[%s] not entity to restore from", self.zone_name)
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

    def _publish_applied_level(self) -> None:
        """Update the zone light after an immediate change or fade step."""
        if self._light_entity is not None:
            is_on = self.zone_brightness > 0
            self._light_entity._attr_is_on = is_on
            self._light_entity._attr_brightness = (
                value_to_brightness((1, 100), self.zone_brightness) if is_on else None
            )
            self._light_entity._attr_color_mode = (
                ColorMode.BRIGHTNESS if is_on else None
            )
            self._light_entity.async_write_ha_state()

    async def apply_zone_level(
        self,
        pct: float,
        *,
        context: Context,
        source_entity_id: str | None,
    ) -> None:
        # TODO: some day implement something that only applies the last call to this
        """Set the zone target and reconcile it."""
        target_pct = min(100.0, max(0.0, float(pct)))
        self._apply_revision += 1
        revision = self._apply_revision
        async with self.set_zone_level_lock:
            if revision != self._apply_revision:
                return
            self._cancel_dimmer_off()
            await self._async_apply_zone_level(
                target_pct,
                context=context,
                source_entity_id=source_entity_id,
            )
            self._publish_applied_level()

            if (
                pct == 0
                and self.dimmer_off_delay_seconds > 0
                and source_entity_id is not None
                and source_entity_id in self.dimmer_by_entity
            ):
                self._pending_dimmer_off_task = self.entry.async_create_background_task(
                    self.hass,
                    self._async_delayed_dimmer_off(
                        context,
                        source_entity_id,
                    ),
                    f"{self.zone_name} delayed dimmer off",
                )

    async def fade_off(self, *, context: Context, source_entity_id: str) -> None:
        """Acknowledge with a dip, then fade the zone continuously to off."""
        self._cancel_fade_off()
        await self.apply_zone_level(
            pct=max(3.0, self.zone_brightness - self.hold_dim_amount),
            context=context,
            source_entity_id=source_entity_id,
        )
        self._pending_fade_off_task = self.entry.async_create_background_task(
            self.hass,
            self._async_fade_off(
                context=context,
            ),
            f"{self.zone_name} fade zone off",
        )

    async def _async_fade_off(self, *, context: Context):
        initial_max_brightness = self.zone_brightness
        last_target = self.zone_brightness
        for second in range(self.fade_off_seconds * 2):
            await asyncio.sleep(0.5)
            if compare_brightness(self.zone_brightness, last_target) != 0:
                DEBUG_LOGGER.info(
                    "[%s] FADE OFF STOPPED: %s != %s",
                    self.zone_name,
                    self.zone_brightness,
                    last_target,
                )
                return
            last_target = (
                calculate_light_brightness_pct(
                    second / 2,
                    range_end=self.fade_off_seconds,
                    brightness_min_pct=0,
                    brightness_max_pct=initial_max_brightness,
                    curve="slow_fade_off",
                )
                or 0
            )
            await self.apply_zone_level(
                last_target, context=context, source_entity_id=None
            )
        await asyncio.sleep(1.5)
        await self.apply_zone_level(0, context=context, source_entity_id=None)

    async def _async_apply_zone_level(
        self,
        pct: float,
        *,
        context: Context,
        source_entity_id: str | None = None,
    ) -> None:
        """Apply one zone level frame to lights and, at the endpoint, dimmers."""
        light_plan = plan_light_actions(
            pct,
            self.light_configs,
            zone_name=self.zone_name,
        )
        dimmer_plan = plan_dimmer_sync(
            pct,
            self.dimmer_configs,
            source_entity_id=source_entity_id,
        )
        switch_plan = plan_switch_sync(
            pct > 0.0,
            self.switch_configs,
        )

        service_context = self._new_internal_context(context)
        calls: list[Awaitable] = []
        calls += self.executor.execute_light_plan(light_plan, context=service_context)
        calls += self.executor.execute_dimmer_plan(
            dimmer_plan,
            context=service_context,
            on_command=self._record_expected_dimmer_update,
        )
        calls += self.executor.execute_switch_plan(switch_plan, context=service_context)
        await asyncio.gather(*calls)
        self.zone_brightness = pct

    def _record_expected_dimmer_update(
        self, entry: DimmerPlanEntry, context: Context
    ) -> None:
        """Remember an actual dimmer command so its delayed state event is ignored."""
        now = time.monotonic()
        updates = self._expected_dimmer_updates.setdefault(entry.entity_id, [])
        updates[:] = [update for update in updates if update.expires_at > now]
        updates.append(
            _ExpectedDimmerUpdate(
                target_pct=entry.target_pct,
                context_id=context.id,
                expires_at=now + _DIMMER_UPDATE_TTL_SECONDS,
            )
        )

    def dimmer_event_ignore_reason(
        self,
        entity_id: str,
        old_state: State | None,
        new_state: State,
        context: Context,
    ) -> str | None:
        """Return why a dimmer event is redundant, if it is safe to discard."""
        now = time.monotonic()
        updates = getattr(self, "_expected_dimmer_updates", {}).get(entity_id, [])
        updates[:] = [update for update in updates if update.expires_at > now]

        observed_pct = (
            0.0 if new_state.state == "off" else brightness_percent(new_state)
        )
        for update in updates:
            if update.context_id != context.id:
                continue
            if update.target_pct is None:
                matches_target = new_state.state == "off"
            elif observed_pct is None:
                # Some dimmers omit brightness in their state even after a
                # brightness command. The unique command context still identifies
                # this as our update; physical inputs with another target pass.
                matches_target = new_state.state == "on"
            else:
                matches_target = (
                    new_state.state == "on"
                    and compare_brightness(observed_pct, update.target_pct) == 0
                ) or (new_state.state == "off" and update.target_pct == 0)
            if matches_target:
                updates.remove(update)
                return "matches pending controller dimmer command"

        # Also skip a genuinely redundant report at the zone's current level.
        # Do not infer a level for an on-state with missing brightness: on->on
        # may be the turn-on fallback case and must be allowed to sync its source.
        if (
            observed_pct is not None
            and compare_brightness(observed_pct, self.zone_brightness) == 0
        ):
            config = self.dimmer_by_entity.get(entity_id)
            turning_on = old_state is None or old_state.state != "on"
            interpreted_pct = (
                config.turn_on_brightness
                if turning_on and config is not None
                else observed_pct
            )
            if compare_brightness(interpreted_pct, self.zone_brightness) == 0:
                return "reported level matches current zone level"

        return None

    async def _async_delayed_dimmer_off(
        self, context: Context, dimmer_entity_id: str
    ) -> None:
        """Turn off dimmers still on at zero after the configured delay."""
        await asyncio.sleep(self.dimmer_off_delay_seconds)
        # in case it wasnt cancled in time
        if self.zone_brightness != 0:
            return
        await asyncio.gather(
            *self.executor.execute_dimmer_plan(
                [DimmerPlanEntry(entity_id=dimmer_entity_id, target_pct=None)],
                context=context,
                on_command=self._record_expected_dimmer_update,
            )
        )

    def shutdown(self) -> None:
        """Cancel zone timers and the target worker during entry unload."""
        self._cancel_dimmer_off()
        self._cancel_fade_off()

    def _cancel_dimmer_off(self):
        self._pending_dimmer_off_task = cancel_task(self._pending_dimmer_off_task)

    def _cancel_fade_off(self):
        self._pending_fade_off_task = cancel_task(self._pending_fade_off_task)

    def _new_internal_context(self, parent_context: Context) -> Context:
        """Create a service context linked to its triggering input."""
        return Context(user_id=parent_context.user_id, parent_id=parent_context.id)
