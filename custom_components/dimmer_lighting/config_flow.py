"""Config and subentry flows for Dimmer Lighting."""

from __future__ import annotations

from typing import Any, ClassVar
from uuid import uuid4

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    ConfigSubentryFlow,
    OptionsFlowWithReload,
    SubentryFlowResult,
)
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME
from homeassistant.core import callback
from homeassistant.helpers import selector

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
    CONF_DEBUG,
    CONF_DIMMER_TURN_ON_BRIGHTNESS,
    CONF_LIGHT_BRIGHTNESS_MAX,
    CONF_LIGHT_BRIGHTNESS_MIN,
    CONF_RANGE_END,
    CONF_RANGE_START,
    DOMAIN,
    SUBENTRY_BUTTON,
    SUBENTRY_DIMMER,
    SUBENTRY_LIGHT,
)

CURVE_OPTIONS = [
    selector.SelectOptionDict(label="Linear", value="linear"),
    selector.SelectOptionDict(label="Square", value="square"),
    selector.SelectOptionDict(label="Square root", value="sqrt"),
    selector.SelectOptionDict(label="Focus", value="focus"),
]


def _entity_selector(entity_domain: str):
    """Create a single-entity selector for the requested domain."""
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=entity_domain))


def _number_selector(
    minimum: int,
    maximum: int,
    *,
    unit: str = "%",
):
    """Create an integer slider selector."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=minimum,
            max=maximum,
            step=1,
            unit_of_measurement=unit,
            mode=selector.NumberSelectorMode.SLIDER,
        )
    )


CURVE_SELECTOR = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=CURVE_OPTIONS,
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)

ZONE_SCHEMA = probatio.Schema({probatio.Required(CONF_NAME): selector.TextSelector()})

DIMMER_CREATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_ENTITY_ID): _entity_selector("light"),
        probatio.Required(CONF_DIMMER_TURN_ON_BRIGHTNESS, default=20): _number_selector(
            1, 100
        ),
    }
)
DIMMER_RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENTITY_ID): _entity_selector("light"),
        probatio.Required(CONF_DIMMER_TURN_ON_BRIGHTNESS, default=20): _number_selector(
            1, 100
        ),
    }
)

LIGHT_CREATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_ENTITY_ID): _entity_selector("light"),
        probatio.Required(CONF_RANGE_START, default=0): _number_selector(0, 100),
        probatio.Required(CONF_RANGE_END, default=100): _number_selector(0, 100),
        probatio.Required(CONF_CURVE, default="linear"): CURVE_SELECTOR,
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MIN, default=2): _number_selector(
            1, 100
        ),
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MAX, default=100): _number_selector(
            1, 100
        ),
    }
)
LIGHT_RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENTITY_ID): _entity_selector("light"),
        probatio.Required(CONF_RANGE_START, default=0): _number_selector(0, 100),
        probatio.Required(CONF_RANGE_END, default=100): _number_selector(0, 100),
        probatio.Required(CONF_CURVE, default="linear"): CURVE_SELECTOR,
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MIN, default=2): _number_selector(
            1, 100
        ),
        probatio.Required(CONF_LIGHT_BRIGHTNESS_MAX, default=100): _number_selector(
            1, 100
        ),
    }
)

BUTTON_CREATE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_NAME): selector.TextSelector(),
        probatio.Required(CONF_ENTITY_ID): _entity_selector("event"),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_CLICK, default="click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_DOUBLE, default="double_click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_HOLD, default="hold"
        ): selector.TextSelector(),
        probatio.Required(CONF_BUTTON_SINGLE_BRIGHTNESS, default=20): _number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_DOUBLE_BRIGHTNESS, default=80): _number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_HOLD_DIM_AMOUNT, default=15): _number_selector(
            0, 100
        ),
        probatio.Required(
            CONF_BUTTON_HOLD_OFF_DELAY_SECONDS, default=30
        ): _number_selector(0, 300, unit="seconds"),
        probatio.Required(CONF_BUTTON_FADE_OUT_ON_HOLD, default=False): (
            selector.BooleanSelector()
        ),
    }
)
BUTTON_RECONFIGURE_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_ENTITY_ID): _entity_selector("event"),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_CLICK, default="click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_DOUBLE, default="double_click"
        ): selector.TextSelector(),
        probatio.Required(
            CONF_BUTTON_EVENT_TYPE_HOLD, default="hold"
        ): selector.TextSelector(),
        probatio.Required(CONF_BUTTON_SINGLE_BRIGHTNESS, default=20): _number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_DOUBLE_BRIGHTNESS, default=80): _number_selector(
            1, 100
        ),
        probatio.Required(CONF_BUTTON_HOLD_DIM_AMOUNT, default=15): _number_selector(
            0, 100
        ),
        probatio.Required(
            CONF_BUTTON_HOLD_OFF_DELAY_SECONDS, default=30
        ): _number_selector(0, 300, unit="seconds"),
        probatio.Required(CONF_BUTTON_FADE_OUT_ON_HOLD, default=False): (
            selector.BooleanSelector()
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
                return self.async_create_entry(
                    title=name,
                    data={CONF_NAME: name},
                )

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
        return {
            SUBENTRY_DIMMER: DimmerSubentryFlow,
            SUBENTRY_LIGHT: LightSubentryFlow,
            SUBENTRY_BUTTON: ButtonSubentryFlow,
        }

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> ZoneOptionsFlow:
        """Return the zone settings flow."""
        return ZoneOptionsFlow()


OPTIONS_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_DEBUG, default=False): selector.BooleanSelector(),
    }
)


class ZoneOptionsFlow(OptionsFlowWithReload):
    """Change zone-level settings."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Configure debugging for this zone."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA,
                {CONF_DEBUG: self.config_entry.options.get(CONF_DEBUG, False)},
            ),
        )


class RoleSubentryFlow(ConfigSubentryFlow):
    """Common create and reconfigure behavior for a zone role."""

    role_type: ClassVar[str]
    create_schema: ClassVar[probatio.Schema]
    reconfigure_schema: ClassVar[probatio.Schema]
    entity_key: ClassVar[str]

    def _entity_is_already_used(
        self, entity_id: str, current_subentry_id: str | None = None
    ) -> bool:
        """Prevent one entity being added twice with the same role."""
        return any(
            subentry.subentry_id != current_subentry_id
            and subentry.data.get(self.entity_key) == entity_id
            for subentry in self._get_entry().get_subentries_of_type(self.role_type)
        )

    def _show_form(
        self,
        *,
        step_id: str,
        schema: probatio.Schema,
        suggested: dict[str, Any],
        errors: dict[str, str] | None = None,
    ) -> SubentryFlowResult:
        """Show this role's form with its current values."""
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(schema, suggested),
            errors=errors,
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Create a role under the zone."""
        errors: dict[str, str] = {}

        if user_input is not None:
            entity_id = user_input[self.entity_key]
            name = user_input[CONF_NAME].strip()
            if not name:
                errors["base"] = "invalid_name"
            elif self._entity_is_already_used(entity_id):
                errors["base"] = "entity_already_configured"
            elif not self._validate_role(user_input):
                errors["base"] = "invalid_range"
            else:
                data = {**user_input, CONF_NAME: name}
                return self.async_create_entry(
                    title=name,
                    data=data,
                    unique_id=uuid4().hex,
                )

        return self._show_form(
            step_id="user",
            schema=self.create_schema,
            suggested=user_input or {},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> SubentryFlowResult:
        """Edit a role's entities or settings."""
        entry = self._get_entry()
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}

        if user_input is not None:
            if self._entity_is_already_used(
                user_input[self.entity_key], subentry.subentry_id
            ):
                errors["base"] = "entity_already_configured"
            elif not self._validate_role(user_input):
                errors["base"] = "invalid_range"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    subentry,
                    data_updates=user_input,
                )

        return self._show_form(
            step_id="reconfigure",
            schema=self.reconfigure_schema,
            suggested={**subentry.data, **(user_input or {})},
            errors=errors,
        )

    def _validate_role(self, user_input: dict[str, Any]) -> bool:
        """Validate role-specific numeric relationships."""
        return True


class DimmerSubentryFlow(RoleSubentryFlow):
    """Configure one dimmer input for a zone."""

    role_type = SUBENTRY_DIMMER
    create_schema = DIMMER_CREATE_SCHEMA
    reconfigure_schema = DIMMER_RECONFIGURE_SCHEMA
    entity_key = CONF_ENTITY_ID


class LightSubentryFlow(RoleSubentryFlow):
    """Configure one light and its dimmer-to-brightness mapping."""

    role_type = SUBENTRY_LIGHT
    create_schema = LIGHT_CREATE_SCHEMA
    reconfigure_schema = LIGHT_RECONFIGURE_SCHEMA
    entity_key = CONF_ENTITY_ID

    def _validate_role(self, user_input: dict[str, Any]) -> bool:
        """Require increasing dimmer and output brightness ranges."""
        return (
            user_input[CONF_RANGE_END] > user_input[CONF_RANGE_START]
            and user_input[CONF_LIGHT_BRIGHTNESS_MAX]
            > user_input[CONF_LIGHT_BRIGHTNESS_MIN]
        )


class ButtonSubentryFlow(RoleSubentryFlow):
    """Configure one button event source for a zone."""

    role_type = SUBENTRY_BUTTON
    create_schema = BUTTON_CREATE_SCHEMA
    reconfigure_schema = BUTTON_RECONFIGURE_SCHEMA
    entity_key = CONF_ENTITY_ID
