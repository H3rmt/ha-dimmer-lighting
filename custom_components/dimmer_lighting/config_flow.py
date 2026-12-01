"""Zone setup and options flows for Dimmer Lighting."""

from __future__ import annotations

from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlow,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_DEBUG,
    CONF_DELAYED_OFF_SECONDS,
    CONF_DIMMER_OFF_DELAY_SECONDS,
    CONF_HOLD_DIM_AMOUNT,
    CONF_TRANSITION_DURATION_SECONDS,
    DEFAULT_DELAYED_OFF_SECONDS,
    DEFAULT_DIMMER_OFF_DELAY_SECONDS,
    DEFAULT_HOLD_DIM_AMOUNT,
    DEFAULT_TRANSITION_DURATION_SECONDS,
    DOMAIN,
)
from .subentries import SUPPORTED_SUBENTRY_FLOWS

ZONE_SCHEMA = probatio.Schema({probatio.Required(CONF_NAME): selector.TextSelector()})
OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_DEBUG, default=False): selector.BooleanSelector(),
        probatio.Required(
            CONF_DIMMER_OFF_DELAY_SECONDS,
            default=DEFAULT_DIMMER_OFF_DELAY_SECONDS,
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=60,
                step=1,
                unit_of_measurement="s",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
        probatio.Required(
            CONF_TRANSITION_DURATION_SECONDS,
            default=DEFAULT_TRANSITION_DURATION_SECONDS,
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=60,
                step=1,
                unit_of_measurement="s",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
        probatio.Required(
            CONF_DELAYED_OFF_SECONDS,
            default=DEFAULT_DELAYED_OFF_SECONDS,
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=3600,
                step=5,
                unit_of_measurement="s",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
        probatio.Required(
            CONF_HOLD_DIM_AMOUNT,
            default=DEFAULT_HOLD_DIM_AMOUNT,
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=100,
                step=1,
                unit_of_measurement="%",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
    }
)


class DimmerLightingConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create one Dimmer Lighting zone."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the zone name."""
        errors: dict[str, str] = {}

        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            if not name:
                errors["base"] = "invalid_name"
            else:
                await self.async_set_unique_id(name.casefold())
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=name, data={CONF_NAME: name})

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                ZONE_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    @classmethod
    @callback
    def async_get_supported_subentry_types(
        cls, config_entry: ConfigEntry
    ) -> dict[str, type[ConfigSubentryFlow]]:
        """Return the role types users can add to a zone."""
        return dict(SUPPORTED_SUBENTRY_FLOWS)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ZoneOptionsFlow:
        """Return the zone settings flow."""
        return ZoneOptionsFlow()


class ZoneOptionsFlow(OptionsFlow):
    """Change zone-level settings."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure debugging, software transitions, and off delays."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA,
                {
                    CONF_DEBUG: self.config_entry.options.get(CONF_DEBUG, False),
                    CONF_DIMMER_OFF_DELAY_SECONDS: self.config_entry.options.get(
                        CONF_DIMMER_OFF_DELAY_SECONDS,
                        DEFAULT_DIMMER_OFF_DELAY_SECONDS,
                    ),
                    CONF_TRANSITION_DURATION_SECONDS: self.config_entry.options.get(
                        CONF_TRANSITION_DURATION_SECONDS,
                        DEFAULT_TRANSITION_DURATION_SECONDS,
                    ),
                    CONF_DELAYED_OFF_SECONDS: self.config_entry.options.get(
                        CONF_DELAYED_OFF_SECONDS, DEFAULT_DELAYED_OFF_SECONDS
                    ),
                    CONF_HOLD_DIM_AMOUNT: self.config_entry.options.get(
                        CONF_HOLD_DIM_AMOUNT, DEFAULT_HOLD_DIM_AMOUNT
                    ),
                },
            ),
        )
