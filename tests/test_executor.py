import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

from homeassistant.core import Context, State

from custom_components.dimmer_lighting.roles.dimmers import DimmerPlanEntry
from custom_components.dimmer_lighting.roles.lights import LightPlanEntry
from custom_components.dimmer_lighting.roles.switches import SwitchPlanEntry
from custom_components.dimmer_lighting.zone.executer import Executor


def make_executor(states: dict[str, State]) -> tuple[Executor, AsyncMock]:
    async_call = AsyncMock()
    hass = SimpleNamespace(
        states=SimpleNamespace(get=states.get),
        services=SimpleNamespace(async_call=async_call),
    )
    return Executor(False, "Test", hass), async_call


async def await_calls(calls):
    await asyncio.gather(*calls)


def test_execute_light_plan_only_adjusts_different_states():
    executor, async_call = make_executor(
        {
            "light.same": State("light.same", "on", {"brightness": 255}),
            "light.off": State("light.off", "off", {}),
            "light.wrong_brightness": State(
                "light.wrong_brightness", "on", {"brightness": 255}
            ),
            "light.wrong_state": State("light.wrong_state", "off", {}),
        }
    )

    calls = executor.execute_light_plan(
        [
            LightPlanEntry("light.same", 100.0),
            LightPlanEntry("light.off", None),
            LightPlanEntry("light.wrong_brightness", 50.0),
            LightPlanEntry("light.wrong_state", 50.0),
            LightPlanEntry("light.missing", None),
        ],
        context=Context(),
    )

    assert len(calls) == 3
    asyncio.run(await_calls(calls))
    assert async_call.await_count == 3


def test_execute_dimmer_plan_only_adjusts_different_states():
    executor, async_call = make_executor(
        {
            "light.same": State("light.same", "on", {"brightness": 255}),
            "light.off": State("light.off", "off", {}),
            "light.wrong": State("light.wrong", "on", {"brightness": 255}),
        }
    )

    calls = executor.execute_dimmer_plan(
        [
            DimmerPlanEntry("light.same", 100.0),
            DimmerPlanEntry("light.off", None),
            DimmerPlanEntry("light.wrong", 50.0),
        ],
        context=Context(),
    )

    assert len(calls) == 1
    asyncio.run(await_calls(calls))
    assert async_call.await_count == 1


def test_execute_dimmer_plan_records_only_commands_that_will_be_sent():
    executor, _async_call = make_executor(
        {
            "light.same": State("light.same", "on", {"brightness": 255}),
            "light.changed": State("light.changed", "off", {}),
        }
    )
    recorded = []
    context = Context()

    calls = executor.execute_dimmer_plan(
        [
            DimmerPlanEntry("light.same", 100.0),
            DimmerPlanEntry("light.changed", 40.0),
        ],
        context=context,
        on_command=lambda entry, command_context: recorded.append(
            (entry, command_context)
        ),
    )

    assert recorded == [(DimmerPlanEntry("light.changed", 40.0), context)]
    asyncio.run(await_calls(calls))


def test_execute_switch_plan_only_adjusts_different_states():
    executor, async_call = make_executor(
        {
            "light.on": State("light.on", "on", {}),
            "light.off": State("light.off", "off", {}),
        }
    )

    calls = executor.execute_switch_plan(
        [
            SwitchPlanEntry("light.on", True),
            SwitchPlanEntry("light.off", False),
            SwitchPlanEntry("light.wrong", True),
            SwitchPlanEntry("light.missing", False),
        ],
        context=Context(),
    )

    assert len(calls) == 2
    asyncio.run(await_calls(calls))
    assert async_call.await_count == 2
