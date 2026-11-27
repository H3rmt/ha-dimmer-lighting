"""Pure brightness-curve calculations used by light subentries."""

import math


def evaluate_curve(curve: str, value: float) -> float:
    """Map a normalized input in [0, 1] through a named curve."""
    value = min(max(value, 0.0), 1.0)

    if curve == "linear":
        return value
    if curve == "square":
        return value * value
    if curve == "sqrt":
        return math.sqrt(value)
    if curve == "focus":
        if value <= 0.5:
            return value * 0.4
        if value <= 0.9:
            return 0.2 + (value - 0.5)
        if value <= 0.95:
            return 0.6 + (value - 0.9) * 4
        return 0.8 + (value - 0.95) * 4

    raise ValueError(f"Unsupported brightness curve: {curve}")


def calculate_light_brightness_pct(
    dimmer_pct: float,
    *,
    dimmer_on: bool,
    range_start: float,
    range_end: float,
    curve: str,
    brightness_min_pct: float,
    brightness_max_pct: float,
) -> float | None:
    """Map a dimmer percentage to a light percentage, or None when it is off."""
    if (
        not dimmer_on
        or dimmer_pct <= 0
        or range_end <= range_start
        or dimmer_pct < range_start
    ):
        return None
    if brightness_max_pct < brightness_min_pct:
        raise ValueError("Maximum light brightness must not be below its minimum")

    normalized = (dimmer_pct - range_start) / (range_end - range_start)
    shaped = evaluate_curve(curve, normalized)
    result = brightness_min_pct + ((brightness_max_pct - brightness_min_pct) * shaped)
    return round(result, 1)
