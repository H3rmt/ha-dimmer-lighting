"""Typed configuration parsed once from zone subentry data."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.const import CONF_ENTITY_ID, CONF_NAME

from .const import (
    CONF_BUTTON_DOUBLE_BRIGHTNESS,
    CONF_BUTTON_EVENT_TYPE_CLICK,
    CONF_BUTTON_EVENT_TYPE_DOUBLE,
    CONF_BUTTON_EVENT_TYPE_HOLD,
    CONF_BUTTON_FADE_OUT_ON_HOLD,
    CONF_BUTTON_HOLD_DIM_AMOUNT,
    CONF_BUTTON_HOLD_OFF_DELAY_SECONDS,
    CONF_BUTTON_SINGLE_BRIGHTNESS,
    CONF_CURVE,
    CONF_DIMMER_TURN_ON_BRIGHTNESS,
    CONF_LIGHT_BRIGHTNESS_MAX,
    CONF_LIGHT_BRIGHTNESS_MIN,
    CONF_RANGE_END,
    CONF_RANGE_START,
    CONF_SWITCH_TURN_ON_BRIGHTNESS,
    DEFAULT_CLICK_BRIGHTNESS,
    DEFAULT_CLICK_EVENT_TYPE,
    DEFAULT_DOUBLE_CLICK_BRIGHTNESS,
    DEFAULT_DOUBLE_CLICK_EVENT_TYPE,
    DEFAULT_HOLD_DIM_AMOUNT,
    DEFAULT_HOLD_EVENT_TYPE,
    DEFAULT_HOLD_OFF_DELAY_SECONDS,
    DEFAULT_TURN_ON_BRIGHTNESS,
    DEFAULT_SWITCH_TURN_ON_BRIGHTNESS,
)


@dataclass(frozen=True)
class DimmerConfig:
    """One dimmer input of a zone."""

    entity_id: str
    name: str
    turn_on_brightness: float

    @classmethod
    def from_subentry(cls, data: Mapping[str, Any]) -> DimmerConfig:
        """Parse one dimmer subentry's data, applying runtime defaults."""
        return cls(
            entity_id=data[CONF_ENTITY_ID],
            name=data[CONF_NAME],
            turn_on_brightness=float(
                data.get(CONF_DIMMER_TURN_ON_BRIGHTNESS, DEFAULT_TURN_ON_BRIGHTNESS)
            ),
        )


@dataclass(frozen=True)
class SwitchConfig:
    """One light entity used as an on/off input of a zone."""

    entity_id: str
    name: str
    turn_on_brightness: float

    @classmethod
    def from_subentry(cls, data: Mapping[str, Any]) -> SwitchConfig:
        """Parse one switch subentry's data, applying runtime defaults."""
        return cls(
            entity_id=data[CONF_ENTITY_ID],
            name=data[CONF_NAME],
            turn_on_brightness=float(
                data.get(
                    CONF_SWITCH_TURN_ON_BRIGHTNESS,
                    DEFAULT_SWITCH_TURN_ON_BRIGHTNESS,
                )
            ),
        )


@dataclass(frozen=True)
class LightConfig:
    """One mapped light of a zone with its dimmer-to-brightness mapping."""

    entity_id: str
    name: str
    range_start: float
    range_end: float
    curve: str
    brightness_min: float
    brightness_max: float

    @classmethod
    def from_subentry(cls, data: Mapping[str, Any]) -> LightConfig:
        """Parse one light subentry's data."""
        return cls(
            entity_id=data[CONF_ENTITY_ID],
            name=data[CONF_NAME],
            range_start=float(data[CONF_RANGE_START]),
            range_end=float(data[CONF_RANGE_END]),
            curve=data[CONF_CURVE],
            brightness_min=float(data[CONF_LIGHT_BRIGHTNESS_MIN]),
            brightness_max=float(data[CONF_LIGHT_BRIGHTNESS_MAX]),
        )


@dataclass(frozen=True)
class ButtonConfig:
    """One button input of a zone with its press behavior."""

    entity_id: str
    name: str
    click_event_type: str
    double_click_event_type: str
    hold_event_type: str
    click_brightness: float
    double_click_brightness: float
    hold_dim_amount: float
    hold_off_delay_seconds: float
    fade_out_on_hold: bool

    @classmethod
    def from_subentry(cls, data: Mapping[str, Any]) -> ButtonConfig:
        """Parse one button subentry's data, applying runtime defaults."""
        return cls(
            entity_id=data[CONF_ENTITY_ID],
            name=data[CONF_NAME],
            click_event_type=data.get(
                CONF_BUTTON_EVENT_TYPE_CLICK, DEFAULT_CLICK_EVENT_TYPE
            ),
            double_click_event_type=data.get(
                CONF_BUTTON_EVENT_TYPE_DOUBLE, DEFAULT_DOUBLE_CLICK_EVENT_TYPE
            ),
            hold_event_type=data.get(
                CONF_BUTTON_EVENT_TYPE_HOLD, DEFAULT_HOLD_EVENT_TYPE
            ),
            click_brightness=float(
                data.get(CONF_BUTTON_SINGLE_BRIGHTNESS, DEFAULT_CLICK_BRIGHTNESS)
            ),
            double_click_brightness=float(
                data.get(CONF_BUTTON_DOUBLE_BRIGHTNESS, DEFAULT_DOUBLE_CLICK_BRIGHTNESS)
            ),
            hold_dim_amount=float(
                data.get(CONF_BUTTON_HOLD_DIM_AMOUNT, DEFAULT_HOLD_DIM_AMOUNT)
            ),
            hold_off_delay_seconds=float(
                data.get(
                    CONF_BUTTON_HOLD_OFF_DELAY_SECONDS,
                    DEFAULT_HOLD_OFF_DELAY_SECONDS,
                )
            ),
            fade_out_on_hold=bool(data.get(CONF_BUTTON_FADE_OUT_ON_HOLD, False)),
        )
