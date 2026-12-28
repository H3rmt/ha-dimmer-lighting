import logging
from collections.abc import Awaitable, Callable

from homeassistant.core import Context, HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError

from ..const import DEBUG_LOGGER
from ..roles.dimmers import DimmerPlanEntry
from ..roles.lights import LightPlanEntry
from ..roles.switches import SwitchPlanEntry
from ..utils import brightness_percent, compare_brightness


class Executor:
    def __init__(
        self, debug_enabled: bool, zone_name: str, hass: HomeAssistant
    ) -> None:
        self.debug_enabled = debug_enabled
        self.zone_name = zone_name
        self.hass = hass

    def execute_light_plan(
        self,
        plan: list[LightPlanEntry],
        *,
        context: Context,
    ) -> list[Awaitable]:
        """Send the planned light commands concurrently."""
        calls: list[Awaitable] = []
        for entry in plan:
            if not self._needs_brightness_adjustment(entry.entity_id, entry.target_pct):
                continue
            if entry.target_pct is None:
                if self.debug_enabled:
                    DEBUG_LOGGER.info(
                        "[%s] APPLY LIGHT: entity=%s target=0",
                        self.zone_name,
                        entry.entity_id,
                    )
                calls.append(
                    _async_turn_off_entities(
                        self.hass,
                        [entry.entity_id],
                        zone_name=self.zone_name,
                        context=context,
                    )
                )
            else:
                if self.debug_enabled:
                    DEBUG_LOGGER.info(
                        "[%s] APPLY LIGHT: entity=%s target=%.0f%%",
                        self.zone_name,
                        entry.entity_id,
                        entry.target_pct,
                    )
                calls.append(
                    _async_turn_on_entities(
                        self.hass,
                        [entry.entity_id],
                        entry.target_pct,
                        zone_name=self.zone_name,
                        context=context,
                    )
                )
        return calls

    def execute_dimmer_plan(
        self,
        plan: list[DimmerPlanEntry],
        *,
        context: Context,
        on_command: Callable[[DimmerPlanEntry, State | None], None] | None = None,
    ) -> list[Awaitable]:
        """Send the planned dimmer synchronization commands."""
        calls: list[Awaitable] = []
        for entry in plan:
            state = self.hass.states.get(entry.entity_id)
            if not self._state_needs_brightness_adjustment(state, entry.target_pct):
                continue
            if on_command is not None:
                on_command(entry, state)
            if entry.target_pct is None:
                if self.debug_enabled:
                    DEBUG_LOGGER.info(
                        "[%s] APPLY DIMMER: entity=%s target=0",
                        self.zone_name,
                        entry.entity_id,
                    )
                calls.append(
                    _async_turn_off_entities(
                        self.hass,
                        [entry.entity_id],
                        zone_name=self.zone_name,
                        context=context,
                    )
                )
            else:
                if self.debug_enabled:
                    DEBUG_LOGGER.info(
                        "[%s] APPLY DIMMER: entity=%s target=%.0f%%",
                        self.zone_name,
                        entry.entity_id,
                        entry.target_pct,
                    )
                calls.append(
                    _async_turn_on_entities(
                        self.hass,
                        [entry.entity_id],
                        entry.target_pct,
                        zone_name=self.zone_name,
                        context=context,
                    )
                )
        return calls

    def execute_switch_plan(
        self,
        plan: list[SwitchPlanEntry],
        *,
        context: Context,
        on_command: Callable[[SwitchPlanEntry], None] | None = None,
    ) -> list[Awaitable]:
        """Send light-service commands for the configured switch lights."""
        calls: list[Awaitable] = []
        for entry in plan:
            state = self.hass.states.get(entry.entity_id)
            if state is not None and state.state == ("on" if entry.on else "off"):
                continue
            if on_command is not None:
                on_command(entry)
            if self.debug_enabled:
                DEBUG_LOGGER.info(
                    "[%s] APPLY SWITCH: entity=%s on=%s",
                    self.zone_name,
                    entry.entity_id,
                    entry.on,
                )
            if entry.on:
                calls.append(
                    _async_turn_on_entities(
                        self.hass,
                        [entry.entity_id],
                        100.0,
                        zone_name=self.zone_name,
                        context=context,
                    )
                )
            else:
                calls.append(
                    _async_turn_off_entities(
                        self.hass,
                        [entry.entity_id],
                        zone_name=self.zone_name,
                        context=context,
                    )
                )
        return calls

    def _needs_brightness_adjustment(
        self, entity_id: str, target_pct: float | None
    ) -> bool:
        """Return whether an entity differs from its planned on/off brightness."""
        return self._state_needs_brightness_adjustment(
            self.hass.states.get(entity_id), target_pct
        )

    @staticmethod
    def _state_needs_brightness_adjustment(
        state: State | None, target_pct: float | None
    ) -> bool:
        """Compare a captured state with its planned on/off brightness."""
        if target_pct is None:
            return state is None or state.state != "off"
        if state is None or state.state != "on":
            return True
        current_pct = brightness_percent(state)
        return current_pct is None or compare_brightness(current_pct, target_pct) != 0


_LOGGER = logging.getLogger(__name__)


async def _async_turn_on_entities(
    hass: HomeAssistant,
    entity_ids: list[str],
    brightness_pct: float,
    *,
    zone_name: str,
    blocking: bool = True,
    context: Context,
) -> None:
    """Call ``light.turn_on`` for one or more entities."""
    service_data: dict[str, object] = {
        "entity_id": entity_ids,
        "brightness_pct": brightness_pct,
    }
    try:
        await hass.services.async_call(
            "light", "turn_on", service_data, blocking=blocking, context=context
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to set light brightness: entities=%s target_pct=%s",
            zone_name,
            entity_ids,
            brightness_pct,
        )


async def _async_turn_off_entities(
    hass: HomeAssistant,
    entity_ids: list[str],
    *,
    zone_name: str,
    blocking: bool = True,
    context: Context,
) -> None:
    """Call ``light.turn_off`` for one or more entities."""
    service_data: dict[str, object] = {"entity_id": entity_ids}
    try:
        await hass.services.async_call(
            "light", "turn_off", service_data, blocking=blocking, context=context
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to turn lights off: entities=%s", zone_name, entity_ids
        )
