"""Shared pure helpers for reading entity state."""

from __future__ import annotations

import asyncio

from homeassistant.core import State
from homeassistant.util.color import brightness_to_value

from .const import BRIGHTNESS_TOLERANCE_PCT


def brightness_percent(state: State | None) -> float | None:
    """Convert a light state's 0-255 brightness attribute to a percentage."""
    if state is None:
        return None

    brightness = state.attributes.get("brightness")
    if brightness is None:
        return None
    return round(brightness_to_value((1, 100), brightness), 1)


def compare_brightness(
    brightness_pct_a: float,
    brightness_pct_b: float,
) -> int:
    """Compare two brightness percentages using the allowed tolerance.

    Return 1 if the first brightness is greater, -1 if it is smaller, and 0
    if the values are within the allowed tolerance.
    """
    difference = brightness_pct_a - brightness_pct_b
    if abs(difference) <= BRIGHTNESS_TOLERANCE_PCT:
        return 0
    return 1 if difference > 0 else -1


def cancel_task(task: asyncio.Task[None] | None) -> None:
    if task is not None and not task.done():
        task.cancel()
    return None
