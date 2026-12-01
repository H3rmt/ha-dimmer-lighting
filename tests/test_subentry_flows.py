"""Tests for the simplified create and advanced reconfigure flows."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

from homeassistant.const import CONF_ENTITY_ID, CONF_NAME

from custom_components.dimmer_lighting.const import (
    CONF_CURVE,
    CONF_LIGHT_BRIGHTNESS_MAX,
    CONF_LIGHT_BRIGHTNESS_MIN,
    CONF_RANGE_END,
    CONF_RANGE_START,
    SUBENTRY_LIGHT,
)
from custom_components.dimmer_lighting.subentries.base import RoleSubentryFlow
from custom_components.dimmer_lighting.subentries.button import ButtonSubentryFlow
from custom_components.dimmer_lighting.subentries.dimmer import DimmerSubentryFlow
from custom_components.dimmer_lighting.subentries.light import LightSubentryFlow
from custom_components.dimmer_lighting.subentries.switch import SwitchSubentryFlow


def test_create_forms_only_request_name_and_entity() -> None:
    """Advanced per-role settings are kept out of the initial create forms."""
    for flow_type in (
        DimmerSubentryFlow,
        LightSubentryFlow,
        ButtonSubentryFlow,
        SwitchSubentryFlow,
    ):
        assert set(flow_type.create_schema.schema) == {CONF_NAME, CONF_ENTITY_ID}


def test_switch_selector_accepts_light_entities_only() -> None:
    """The switch role is implemented with a light entity."""
    selector = SwitchSubentryFlow.create_schema.schema[CONF_ENTITY_ID]

    assert selector.config["domain"] == ["light"]


def test_entity_cannot_be_reused_across_roles() -> None:
    """Entity uniqueness spans all role types within the current zone."""
    existing = SimpleNamespace(
        subentry_id="existing-light", data={CONF_ENTITY_ID: "light.shared"}
    )
    get_subentries = Mock(
        side_effect=lambda role_type: [existing] if role_type == SUBENTRY_LIGHT else []
    )
    flow = SimpleNamespace(
        entity_key=CONF_ENTITY_ID,
        _get_entry=lambda: SimpleNamespace(get_subentries_of_type=get_subentries),
    )

    assert RoleSubentryFlow._entity_is_already_used(flow, "light.shared")
    assert not RoleSubentryFlow._entity_is_already_used(
        flow, "light.shared", current_subentry_id="existing-light"
    )


def test_reconfigure_keeps_existing_entity_assignments_editable() -> None:
    """Legacy duplicate assignments can still be edited without changing ID."""
    subentry = SimpleNamespace(
        subentry_id="existing-light", data={CONF_ENTITY_ID: "light.shared"}
    )
    update = Mock(return_value="updated")
    is_used = Mock(return_value=True)
    flow = SimpleNamespace(
        entity_key=CONF_ENTITY_ID,
        _get_entry=lambda: object(),
        _get_reconfigure_subentry=lambda: subentry,
        _entity_is_already_used=is_used,
        _validate_role=Mock(return_value=True),
        async_update_and_abort=update,
    )

    result = asyncio.run(
        RoleSubentryFlow.async_step_reconfigure(flow, {CONF_ENTITY_ID: "light.shared"})
    )

    assert result == "updated"
    is_used.assert_not_called()


def test_light_create_persists_default_mapping_for_later_configuration() -> None:
    """A basic light creation still stores a complete initial mapping."""
    create_entry = Mock(return_value="created")
    flow = SimpleNamespace(
        entity_key=CONF_ENTITY_ID,
        create_defaults=LightSubentryFlow.create_defaults,
        _entity_is_already_used=Mock(return_value=False),
        _validate_role=lambda data: data[CONF_RANGE_END] > data[CONF_RANGE_START],
        async_create_entry=create_entry,
    )

    result = asyncio.run(
        RoleSubentryFlow.async_step_user(
            flow,
            {CONF_NAME: "  Dining  ", CONF_ENTITY_ID: "light.dining"},
        )
    )

    assert result == "created"
    create_entry.assert_called_once()
    data = create_entry.call_args.kwargs["data"]
    assert data == {
        CONF_NAME: "Dining",
        CONF_ENTITY_ID: "light.dining",
        CONF_RANGE_START: 0,
        CONF_RANGE_END: 100,
        CONF_CURVE: "linear",
        CONF_LIGHT_BRIGHTNESS_MIN: 2,
        CONF_LIGHT_BRIGHTNESS_MAX: 100,
    }
