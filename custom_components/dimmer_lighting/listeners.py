"""State listeners and button actions for a Dimmer Lighting zone."""

import asyncio
import logging
from uuid import uuid4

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

_HOLD_ACK_TRANSITION_SECONDS = 0.15
_HOLD_ACK_DWELL_SECONDS = 0.25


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
    """Return the reduced brightness used for the hold acknowledgement pulse."""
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
    button_lock = asyncio.Lock()
    pending_hold_task: asyncio.Task[None] | None = None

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

    if not button_entities:
        return

    async def _handle_button_event(
        entity_id: str,
        event_type: str,
        event_context: Context,
    ) -> None:
        """Serialize button actions and cancel an earlier wait-to-off timer."""
        nonlocal pending_hold_task

        async with button_lock:
            if pending_hold_task is not None and not pending_hold_task.done():
                pending_hold_task.cancel()
            pending_hold_task = None

            if not dimmer_entities:
                _LOGGER.warning(
                    "Zone %s received %s from %s but has no configured dimmers",
                    zone_name,
                    event_type,
                    entity_id,
                )
                return

            button = buttons_by_entity[entity_id]
            if event_type == button.data[CONF_BUTTON_EVENT_TYPE_CLICK]:
                await _apply_button_level(
                    hass,
                    dimmer_entities,
                    button.data[CONF_BUTTON_SINGLE_BRIGHTNESS],
                    zone_name=zone_name,
                    event_context=event_context,
                    debug_enabled=debug_enabled,
                )
                return

            if event_type == button.data[CONF_BUTTON_EVENT_TYPE_DOUBLE]:
                await _apply_button_level(
                    hass,
                    dimmer_entities,
                    button.data[CONF_BUTTON_DOUBLE_BRIGHTNESS],
                    zone_name=zone_name,
                    event_context=event_context,
                    debug_enabled=debug_enabled,
                )
                return

            if event_type != button.data[CONF_BUTTON_EVENT_TYPE_HOLD]:
                return

            hold_start_pct = hold_start_brightness_pct(
                button.data[CONF_BUTTON_SINGLE_BRIGHTNESS],
                button.data[CONF_BUTTON_HOLD_DIM_AMOUNT],
            )
            hold_delay = button.data[CONF_BUTTON_HOLD_OFF_DELAY_SECONDS]
            fade_out = button.data.get(CONF_BUTTON_FADE_OUT_ON_HOLD, False)
            await _pulse_hold_acknowledgement(
                hass,
                dimmer_entities,
                hold_start_pct,
                zone_name=zone_name,
                button_entity=entity_id,
                event_context=event_context,
                debug_enabled=debug_enabled,
            )

            if fade_out:
                await _turn_dimmers_off(
                    hass,
                    dimmer_entities,
                    zone_name=zone_name,
                    event_context=event_context,
                    transition=hold_delay,
                )
            elif hold_delay > 0:
                pending_hold_task = entry.async_create_background_task(
                    hass,
                    _turn_off_after_delay(
                        hass,
                        dimmer_entities,
                        hold_delay,
                        zone_name=zone_name,
                        event_context=event_context,
                        button_lock=button_lock,
                    ),
                    f"{zone_name} hold-off",
                )
            else:
                await _turn_dimmers_off(
                    hass,
                    dimmer_entities,
                    zone_name=zone_name,
                    event_context=event_context,
                )

    @callback
    def _button_changed(event: Event[EventStateChangedData]) -> None:
        """Dispatch configured click, double-click, and hold event types."""
        new_state = event.data["new_state"]
        if new_state is None:
            return

        event_type = new_state.attributes.get("event_type")
        if not isinstance(event_type, str):
            return
        if debug_enabled:
            _DEBUG_LOGGER.info(
                "Zone %s button event received: entity=%s state=%s event_type=%s",
                zone_name,
                event.data["entity_id"],
                new_state.state,
                event_type,
            )

        button = buttons_by_entity[event.data["entity_id"]]
        if event_type not in (
            button.data[CONF_BUTTON_EVENT_TYPE_CLICK],
            button.data[CONF_BUTTON_EVENT_TYPE_DOUBLE],
            button.data[CONF_BUTTON_EVENT_TYPE_HOLD],
        ):
            return

        entry.async_create_background_task(
            hass,
            _handle_button_event(event.data["entity_id"], event_type, event.context),
            f"{zone_name} button {event_type}",
        )

    entry.async_on_unload(
        async_track_state_change_event(hass, button_entities, _button_changed)
    )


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

    if turn_off:
        await _turn_dimmers_off(
            hass,
            dimmer_entities,
            zone_name=zone_name,
            event_context=event_context,
        )
        return

    try:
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


async def _pulse_hold_acknowledgement(
    hass: HomeAssistant,
    dimmer_entities: list[str],
    brightness_pct: float,
    *,
    zone_name: str,
    button_entity: str,
    event_context: Context,
    debug_enabled: bool,
) -> None:
    """Briefly dim the zone, then restore the dimmers' exact prior states."""
    scene_id = f"dimmer_hold_ack_{uuid4().hex}"
    scene_entity = f"scene.{scene_id}"

    try:
        await hass.services.async_call(
            "scene",
            "create",
            {"scene_id": scene_id, "snapshot_entities": dimmer_entities},
            blocking=True,
            context=event_context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s could not snapshot dimmers for hold feedback", zone_name
        )
        return

    if debug_enabled:
        _DEBUG_LOGGER.info(
            "Zone %s hold acknowledgement: button=%s dimmers=%s temporary_level=%s%%",
            zone_name,
            button_entity,
            dimmer_entities,
            brightness_pct,
        )

    try:
        await hass.services.async_call(
            "light",
            "turn_on",
            {
                "entity_id": dimmer_entities,
                "brightness_pct": brightness_pct,
                "transition": 0.15,
            },
            blocking=True,
            context=event_context,
        )
        await asyncio.sleep(_HOLD_ACK_DWELL_SECONDS)
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s could not pulse dimmers for hold feedback", zone_name
        )
    finally:
        try:
            await hass.services.async_call(
                "scene",
                "turn_on",
                {"entity_id": scene_entity, "transition": 0.15},
                blocking=True,
                context=event_context,
            )
        except HomeAssistantError:
            _LOGGER.exception(
                "Zone %s could not restore hold feedback snapshot", zone_name
            )
        finally:
            try:
                await hass.services.async_call(
                    "scene",
                    "delete",
                    {"entity_id": scene_entity},
                    blocking=True,
                    context=event_context,
                )
            except HomeAssistantError:
                _LOGGER.exception(
                    "Zone %s could not remove hold feedback scene", zone_name
                )


async def _turn_dimmers_off(
    hass: HomeAssistant,
    dimmer_entities: list[str],
    *,
    zone_name: str,
    event_context: Context,
    transition: float | None = None,
) -> None:
    """Turn off the zone dimmers, optionally using a light transition."""
    service_data: dict[str, object] = {"entity_id": dimmer_entities}
    if transition is not None:
        service_data["transition"] = transition

    try:
        await hass.services.async_call(
            "light",
            "turn_off",
            service_data,
            blocking=True,
            context=event_context,
        )
    except HomeAssistantError:
        _LOGGER.exception(
            "Zone %s failed to turn off dimmers %s", zone_name, dimmer_entities
        )


async def _turn_off_after_delay(
    hass: HomeAssistant,
    dimmer_entities: list[str],
    hold_delay_seconds: float,
    *,
    zone_name: str,
    event_context: Context,
    button_lock: asyncio.Lock,
) -> None:
    """Wait, then turn off unless another button event supersedes this hold."""
    await asyncio.sleep(hold_delay_seconds)
    async with button_lock:
        await _turn_dimmers_off(
            hass,
            dimmer_entities,
            zone_name=zone_name,
            event_context=event_context,
        )
