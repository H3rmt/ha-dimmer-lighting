"""Shared behavior and selectors for zone role subentries."""

from __future__ import annotations

from typing import Any, ClassVar
from uuid import uuid4

import probatio
from homeassistant.config_entries import ConfigSubentryFlow, SubentryFlowResult
from homeassistant.const import CONF_ENTITY_ID, CONF_NAME
from homeassistant.helpers import selector

from ..const import SUBENTRY_BUTTON, SUBENTRY_DIMMER, SUBENTRY_LIGHT, SUBENTRY_SWITCH


_ENTITY_ROLE_TYPES = (
    SUBENTRY_DIMMER,
    SUBENTRY_LIGHT,
    SUBENTRY_BUTTON,
    SUBENTRY_SWITCH,
)


def entity_selector(entity_domain: str):
    """Create a single-entity selector for the requested domain."""
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=entity_domain))


def number_selector(minimum: int, maximum: int, *, unit: str = "%"):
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


class RoleSubentryFlow(ConfigSubentryFlow):
    """Common create and reconfigure behavior for a zone role."""

    role_type: ClassVar[str]
    create_schema: ClassVar[probatio.Schema]
    reconfigure_schema: ClassVar[probatio.Schema]
    create_defaults: ClassVar[dict[str, Any]] = {}
    entity_key: ClassVar[str] = CONF_ENTITY_ID

    def _entity_is_already_used(
        self, entity_id: str, current_subentry_id: str | None = None
    ) -> bool:
        """Prevent one entity from being assigned multiple roles in a zone."""
        entry = self._get_entry()
        return any(
            subentry.subentry_id != current_subentry_id
            and subentry.data.get(self.entity_key) == entity_id
            for role_type in _ENTITY_ROLE_TYPES
            for subentry in entry.get_subentries_of_type(role_type)
        )

    def _show_form(
        self,
        *,
        step_id: str,
        schema: probatio.Schema,
        suggested: dict[str, Any],
        errors: dict[str, str] | None = None,
    ) -> SubentryFlowResult:
        """Show a role form with current values prefilled."""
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
            data = {**self.create_defaults, **user_input, CONF_NAME: name}
            if not name:
                errors["base"] = "invalid_name"
            elif self._entity_is_already_used(entity_id):
                errors["base"] = "entity_already_configured"
            elif not self._validate_role(data):
                errors["base"] = "invalid_range"
            else:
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
        """Edit a role's entity or settings."""
        entry = self._get_entry()
        subentry = self._get_reconfigure_subentry()
        errors: dict[str, str] = {}

        if user_input is not None:
            entity_id = user_input[self.entity_key]
            current_entity_id = subentry.data.get(self.entity_key)
            if entity_id != current_entity_id and self._entity_is_already_used(
                entity_id, subentry.subentry_id
            ):
                errors["base"] = "entity_already_configured"
            elif not self._validate_role(user_input):
                errors["base"] = "invalid_range"
            else:
                # The entry has an update listener that reloads it, so this
                # must not use async_update_reload_and_abort.
                return self.async_update_and_abort(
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
        """Allow a role to add type-specific validation."""
        return True
