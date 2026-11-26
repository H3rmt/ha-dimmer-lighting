"""Role-specific config subentry flows."""

from homeassistant.config_entries import ConfigSubentryFlow

from ..const import SUBENTRY_BUTTON, SUBENTRY_DIMMER, SUBENTRY_LIGHT
from .button import ButtonSubentryFlow
from .dimmer import DimmerSubentryFlow
from .light import LightSubentryFlow

SUPPORTED_SUBENTRY_FLOWS: dict[str, type[ConfigSubentryFlow]] = {
    SUBENTRY_DIMMER: DimmerSubentryFlow,
    SUBENTRY_LIGHT: LightSubentryFlow,
    SUBENTRY_BUTTON: ButtonSubentryFlow,
}
