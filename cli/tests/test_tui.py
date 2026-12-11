import asyncio

from fastapi.testclient import TestClient

from flagship.config.profile import load_profile
from flagship.context import State
from flagship.output import Output
from flagship.tui.app import FlagshipTUI


def _state(core):
    return State(out=Output(json_mode=False, plain=False, quiet=True, verbose=False, no_color=True),
                 profile=load_profile(None, None), timeout=5, lang="ja", verbose=False,
                 transport_client=TestClient(core))


def test_tui_boots_and_navigates(core):
    async def scenario():
        app = FlagshipTUI(_state(core))
        async with app.run_test(size=(120, 36)) as pilot:
            await pilot.pause(0.3)
            top = str(app.query_one("#topbar").render())
            assert "Core connected" in top
            app.show("diagnostics")
            await pilot.pause(0.3)
            await pilot.press("ctrl+k")
            assert app.focused.id == "prompt"
            await pilot.press("question_mark")
            await pilot.press("ctrl+q")
    asyncio.run(scenario())


def test_tui_small_terminal(core):
    async def scenario():
        app = FlagshipTUI(_state(core), theme="oled_black")
        async with app.run_test(size=(60, 20)) as pilot:
            await pilot.pause(0.2)
            await pilot.press("ctrl+q")
    asyncio.run(scenario())
