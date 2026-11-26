"""Config and options flows for Dimmer Lighting."""

from typing import Any

import probatio

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_BACKGROUND_CURVE,
    CONF_BACKGROUND_LIGHTS,
    CONF_BACKGROUND_MAX,
    CONF_BUTTON_BRIGHTNESS,
    CONF_BUTTON_DOUBLE_BRIGHTNESS,
    CONF_BUTTON_EVENTS,
    CONF_CLICK_EVENT_TYPE,
    CONF_DOUBLE_CLICK_EVENT_TYPE,
    CONF_DIMMER_ENTITIES,
    CONF_HOLD_EVENT_TYPE,
    CONF_HOLD_OFF_DELAY_SECONDS,
    CONF_MAIN_CURVE,
    CONF_MAIN_END,
    CONF_MAIN_LIGHTS,
    CONF_MAIN_START,
    CONF_TURN_ON_BRIGHTNESS,
    CONF_WORK_CURVE,
    CONF_WORK_END,
    CONF_WORK_LIGHTS,
    CONF_WORK_START,
    DEFAULTS,
    DOMAIN,
)


CURVE_OPTIONS = [
    selector.SelectOptionDict(label="Linear", value="linear"),
    selector.SelectOptionDict(label="Square", value="square"),
    selector.SelectOptionDict(label="Square root", value="sqrt"),
    selector.SelectOptionDict(label="Focus", value="focus"),
]


def _entity_selector(domain: str) -> selector.EntitySelector:
    """Return a multi-entity selector limited to one domain."""
    return selector.EntitySelector(
        selector.EntitySelectorConfig(domain=domain, multiple=True)
    )


def _percent_selector(maximum: int = 100) -> selector.NumberSelector:
    """Return a percentage slider."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=0,
            max=maximum,
            step=1,
            unit_of_measurement="%",
            mode=selector.NumberSelectorMode.SLIDER,
        )
    )


def _curve_selector() -> selector.SelectSelector:
    """Return the supported brightness-curve selector."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=CURVE_OPTIONS,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


CONFIG_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_DIMMER_ENTITIES): _entity_selector("light"),
        probatio.Optional(CONF_BACKGROUND_LIGHTS, default=[]): _entity_selector(
            "light"
        ),
        probatio.Optional(CONF_MAIN_LIGHTS, default=[]): _entity_selector("light"),
        probatio.Optional(CONF_WORK_LIGHTS, default=[]): _entity_selector("light"),
        probatio.Optional(CONF_BUTTON_EVENTS, default=[]): _entity_selector("event"),
    }
)


OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_DIMMER_ENTITIES): _entity_selector("light"),
        probatio.Optional(CONF_BACKGROUND_LIGHTS, default=[]): _entity_selector(
            "light"
        ),
        probatio.Optional(CONF_MAIN_LIGHTS, default=[]): _entity_selector("light"),
        probatio.Optional(CONF_WORK_LIGHTS, default=[]): _entity_selector("light"),
        probatio.Optional(CONF_BUTTON_EVENTS, default=[]): _entity_selector("event"),
        probatio.Required(
            CONF_BACKGROUND_MAX, default=DEFAULTS[CONF_BACKGROUND_MAX]
        ): _percent_selector(),
        probatio.Required(
            CONF_MAIN_START, default=DEFAULTS[CONF_MAIN_START]
        ): _percent_selector(),
        probatio.Required(
            CONF_MAIN_END, default=DEFAULTS[CONF_MAIN_END]
        ): _percent_selector(),
        probatio.Required(
            CONF_WORK_START, default=DEFAULTS[CONF_WORK_START]
        ): _percent_selector(),
        probatio.Required(
            CONF_WORK_END, default=DEFAULTS[CONF_WORK_END]
        ): _percent_selector(maximum=120),
        probatio.Required(
            CONF_BACKGROUND_CURVE, default=DEFAULTS[CONF_BACKGROUND_CURVE]
        ): _curve_selector(),
        probatio.Required(
            CONF_MAIN_CURVE, default=DEFAULTS[CONF_MAIN_CURVE]
        ): _curve_selector(),
        probatio.Required(
            CONF_WORK_CURVE, default=DEFAULTS[CONF_WORK_CURVE]
        ): _curve_selector(),
        probatio.Required(
            CONF_TURN_ON_BRIGHTNESS, default=DEFAULTS[CONF_TURN_ON_BRIGHTNESS]
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1,
                max=100,
                step=1,
                unit_of_measurement="%",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
        probatio.Required(
            CONF_BUTTON_BRIGHTNESS, default=DEFAULTS[CONF_BUTTON_BRIGHTNESS]
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1,
                max=100,
                step=1,
                unit_of_measurement="%",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
        probatio.Required(
            CONF_BUTTON_DOUBLE_BRIGHTNESS,
            default=DEFAULTS[CONF_BUTTON_DOUBLE_BRIGHTNESS],
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=1,
                max=100,
                step=1,
                unit_of_measurement="%",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
        probatio.Required(
            CONF_HOLD_OFF_DELAY_SECONDS,
            default=DEFAULTS[CONF_HOLD_OFF_DELAY_SECONDS],
        ): selector.NumberSelector(
            selector.NumberSelectorConfig(
                min=0,
                max=300,
                step=1,
                unit_of_measurement="seconds",
                mode=selector.NumberSelectorMode.SLIDER,
            )
        ),
        probatio.Required(
            CONF_CLICK_EVENT_TYPE, default=DEFAULTS[CONF_CLICK_EVENT_TYPE]
        ): selector.TextSelector(),
        probatio.Required(
            CONF_DOUBLE_CLICK_EVENT_TYPE,
            default=DEFAULTS[CONF_DOUBLE_CLICK_EVENT_TYPE],
        ): selector.TextSelector(),
        probatio.Required(
            CONF_HOLD_EVENT_TYPE, default=DEFAULTS[CONF_HOLD_EVENT_TYPE]
        ): selector.TextSelector(),
    }
)


class DimmerLightingConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle creation of a lighting setup."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up a named lighting setup and its entities."""
        errors: dict[str, str] = {}

        if user_input is not None:
            if not user_input.get(CONF_DIMMER_ENTITIES):
                errors["base"] = "no_dimmers"
            elif not any(
                user_input.get(entity_key)
                for entity_key in (
                    CONF_BACKGROUND_LIGHTS,
                    CONF_MAIN_LIGHTS,
                    CONF_WORK_LIGHTS,
                )
            ):
                errors["base"] = "no_lighting_targets"
            else:
                name = user_input[CONF_NAME].strip()
                if not name:
                    errors["base"] = "invalid_name"
                else:
                    await self.async_set_unique_id(name.casefold())
                    self._abort_if_unique_id_configured()

                    options = {
                        **DEFAULTS,
                        **{
                            key: value
                            for key, value in user_input.items()
                            if key != CONF_NAME
                        },
                    }
                    return self.async_create_entry(
                        title=name,
                        data={CONF_NAME: name},
                        options=options,
                    )

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                CONFIG_SCHEMA, user_input or {}
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        _config_entry: ConfigEntry,
    ) -> DimmerLightingOptionsFlow:
        """Return the options flow."""
        return DimmerLightingOptionsFlow()


class DimmerLightingOptionsFlow(OptionsFlowWithReload):
    """Handle updates to a lighting setup."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Edit entity selections and lighting behavior."""
        if user_input is not None:
            if not user_input.get(CONF_DIMMER_ENTITIES):
                return self.async_show_form(
                    step_id="init",
                    data_schema=self.add_suggested_values_to_schema(
                        OPTIONS_SCHEMA,
                        {**self.config_entry.options, **user_input},
                    ),
                    errors={"base": "no_dimmers"},
                )
            if not any(
                user_input.get(entity_key)
                for entity_key in (
                    CONF_BACKGROUND_LIGHTS,
                    CONF_MAIN_LIGHTS,
                    CONF_WORK_LIGHTS,
                )
            ):
                return self.async_show_form(
                    step_id="init",
                    data_schema=self.add_suggested_values_to_schema(
                        OPTIONS_SCHEMA,
                        {**self.config_entry.options, **user_input},
                    ),
                    errors={"base": "no_lighting_targets"},
                )
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA,
                {**DEFAULTS, **self.config_entry.options, **self.config_entry.data},
            ),
        )
