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
    if curve == "slow_fade_off":
        return 1 - value**10

    raise ValueError(f"Unsupported brightness curve: {curve}")


def calculate_light_brightness_pct(
    pct: float,
    *,
    curve: str,
    range_start: float = 0.0,
    range_end: float = 100.0,
    brightness_min_pct: float = 0.0,
    brightness_max_pct: float = 100.0,
) -> float | None:
    """Map a percentage to a light percentage, or None below its range."""
    if brightness_max_pct < brightness_min_pct:
        raise ValueError("Maximum light brightness must not be below its minimum")
    if pct <= 0 or range_end <= range_start or pct < range_start:
        return None

    normalized = (pct - range_start) / (range_end - range_start)
    shaped = evaluate_curve(curve, normalized)
    result = brightness_min_pct + ((brightness_max_pct - brightness_min_pct) * shaped)
    return round(result, 1)
