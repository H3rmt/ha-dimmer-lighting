"""Shared pure helpers for reading entity state."""

from __future__ import annotations

from homeassistant.core import State


def brightness_percent(state: State | None) -> float | None:
    """Convert a light state's 0-255 brightness attribute to a percentage."""
    if state is None:
        return None

    brightness = state.attributes.get("brightness")
    if brightness is None:
        return None
    return round(float(brightness) * 100 / 255, 1)
