"""State listeners for a Dimmer Lighting zone."""

import asyncio
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_ENTITY_ID
from homeassistant.core import (
    Context,
    Event,
    EventStateChangedData,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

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
    SUBENTRY_BUTTON,
    SUBENTRY_DIMMER,
)

_LOGGER = logging.getLogger(__name__)
_DEBUG_LOGGER = logging.getLogger(f"{__package__}.debug")
_DEBUG_LOGGER.setLevel(logging.INFO)


def _brightness_percent(state: State | None) -> float | None:
    """Return a light state's brightness attribute as a percentage."""
    if state is None:
        return None

    brightness = state.attributes.get("brightness")
    if brightness is None:
        return None
    return round(float(brightness) * 100 / 255, 1)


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
    """Return the reduced brightness used by wait-then-off hold mode."""
    return max(1.0, click_brightness_pct - hold_dim_amount_pct)


def async_setup_listeners(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Listen to configured dimmer and button entities for this zone."""
    dimmer_entities = [
        subentry.data[CONF_ENTITY_ID]
        for subentry in entry.get_subentries_of_type(SUBENTRY_DIMMER)
    ]
    buttons_by_entity = {
        subentry.data[CONF_ENTITY_ID]: subentry
        for subentry in entry.get_subentries_of_type(SUBENTRY_BUTTON)
    }
    button_entities = list(buttons_by_entity)
    debug_enabled = entry.runtime_data.debug_enabled
    zone_name = entry.title

    if debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s debug logging enabled: watching %d dimmers and %d buttons",
            zone_name,
            len(dimmer_entities),
            len(button_entities),
        )

    if dimmer_entities:

        @callback
        def _dimmer_changed(event: Event[EventStateChangedData]) -> None:
            """Log a dimmer state or brightness change when debugging is enabled."""
            if not debug_enabled:
                return

            old_state = event.data["old_state"]
            new_state = event.data["new_state"]
            _DEBUG_LOGGER.info(
                "Zone %s dimmer update: entity=%s old=%s (%s%%) new=%s (%s%%)",
                zone_name,
                event.data["entity_id"],
                old_state.state if old_state is not None else None,
                _brightness_percent(old_state),
                new_state.state if new_state is not None else None,
                _brightness_percent(new_state),
            )

        entry.async_on_unload(
            async_track_state_change_event(hass, dimmer_entities, _dimmer_changed)
        )

    if button_entities:
        pending_hold_task: asyncio.Task[None] | None = None

        @callback
        def _button_changed(event: Event[EventStateChangedData]) -> None:
            """Handle a button event entity update."""
            nonlocal pending_hold_task

            new_state = event.data["new_state"]
            if new_state is None:
                return

            event_type = new_state.attributes.get("event_type")
            if debug_enabled:
                _DEBUG_LOGGER.info(
                    "Zone %s button event received: entity=%s state=%s event_type=%s",
                    zone_name,
                    event.data["entity_id"],
                    new_state.state,
                    event_type,
                )

            if event_type is None:
                return

            button = buttons_by_entity[event.data["entity_id"]]
            if event_type == button.data[CONF_BUTTON_EVENT_TYPE_CLICK]:
                brightness_pct = button.data[CONF_BUTTON_SINGLE_BRIGHTNESS]
            elif event_type == button.data[CONF_BUTTON_EVENT_TYPE_DOUBLE]:
                brightness_pct = button.data[CONF_BUTTON_DOUBLE_BRIGHTNESS]
            elif event_type == button.data[CONF_BUTTON_EVENT_TYPE_HOLD]:
                brightness_pct = None
            else:
                return

            if not dimmer_entities:
                _LOGGER.warning(
                    "Zone %s received %s from %s but has no configured dimmers",
                    zone_name,
                    event_type,
                    event.data["entity_id"],
                )
                return

            if pending_hold_task is not None and not pending_hold_task.done():
                pending_hold_task.cancel()
            pending_hold_task = None

            if event_type == button.data[CONF_BUTTON_EVENT_TYPE_HOLD]:
                fade_out = button.data.get(CONF_BUTTON_FADE_OUT_ON_HOLD, False)
                hold_delay = button.data[CONF_BUTTON_HOLD_OFF_DELAY_SECONDS]
                hold_start = hold_start_brightness_pct(
                    button.data[CONF_BUTTON_SINGLE_BRIGHTNESS],
                    button.data[CONF_BUTTON_HOLD_DIM_AMOUNT],
                )
                pending_hold_task = hass.async_create_task(
                    _apply_button_hold(
                        hass,
                        dimmer_entities,
                        hold_start,
                        hold_delay,
                        fade_out=fade_out,
                        zone_name=zone_name,
                        button_entity=event.data["entity_id"],
                        event_context=event.context,
                        debug_enabled=debug_enabled,
                    )
                )
                return

            if brightness_pct is None:
                return

            hass.async_create_task(
                _apply_button_level(
                    hass,
                    dimmer_entities,
                    brightness_pct,
                    zone_name=zone_name,
                    event_context=event.context,
                    debug_enabled=debug_enabled,
                )
            )

        entry.async_on_unload(
            async_track_state_change_event(hass, button_entities, _button_changed)
        )

        def _cancel_pending_hold() -> None:
            if pending_hold_task is not None and not pending_hold_task.done():
                pending_hold_task.cancel()

        entry.async_on_unload(_cancel_pending_hold)


async def _apply_button_level(
    hass: HomeAssistant,
    dimmer_entities: list[str],
    brightness_pct: float,
    *,
    zone_name: str,
    event_context: Context,
    debug_enabled: bool,
) -> None:
    """Toggle off near/above the requested level, otherwise set that level."""
    active_brightnesses = {}
    for entity_id in dimmer_entities:
        state = hass.states.get(entity_id)
        if state is None or state.state != "on":
            continue
        current_brightness_pct = _brightness_percent(state)
        if current_brightness_pct is not None:
            active_brightnesses[entity_id] = current_brightness_pct

    turn_off = should_turn_zone_off(list(active_brightnesses.values()), brightness_pct)

    if debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s button decision: target=%s%% active=%s margin=%s%% action=%s",
            zone_name,
            brightness_pct,
            active_brightnesses,
            BUTTON_TOGGLE_MARGIN_PCT,
            "turn_off" if turn_off else "set_brightness",
        )

    try:
        if turn_off:
            await hass.services.async_call(
                "light",
                "turn_off",
                {"entity_id": dimmer_entities},
                blocking=True,
                context=event_context,
            )
        else:
            await hass.services.async_call(
                "light",
                "turn_on",
                {"entity_id": dimmer_entities, "brightness_pct": brightness_pct},
                blocking=True,
                context=event_context,
            )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to set dimmers %s to %s%%",
            zone_name,
            dimmer_entities,
            brightness_pct,
        )


async def _apply_button_hold(
    hass: HomeAssistant,
    dimmer_entities: list[str],
    hold_start_pct: float,
    hold_delay_seconds: float,
    *,
    fade_out: bool,
    zone_name: str,
    button_entity: str,
    event_context: Context,
    debug_enabled: bool,
) -> None:
    """Run the configured immediate-off or transition-based hold effect."""
    if debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s hold event: button=%s mode=%s duration=%ss",
            zone_name,
            button_entity,
            "fade" if fade_out else "wait_then_off",
            hold_delay_seconds,
        )

    try:
        if fade_out:
            await hass.services.async_call(
                "light",
                "turn_off",
                {
                    "entity_id": dimmer_entities,
                    "transition": hold_delay_seconds,
                },
                blocking=True,
                context=event_context,
            )
            return

        await hass.services.async_call(
            "light",
            "turn_on",
            {"entity_id": dimmer_entities, "brightness_pct": hold_start_pct},
            blocking=True,
            context=event_context,
        )
        await asyncio.sleep(hold_delay_seconds)
        await hass.services.async_call(
            "light",
            "turn_off",
            {"entity_id": dimmer_entities},
            blocking=True,
            context=event_context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to complete hold action for %s",
            zone_name,
            button_entity,
        )
