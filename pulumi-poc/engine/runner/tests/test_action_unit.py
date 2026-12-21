from __future__ import annotations

import pytest

from engine.runner import RunnerError, StackAction


class TestStackAction:
    def test_values_are_the_make_targets(self):
        assert [_a.value for _a in StackAction] == [
            "deploy",
            "preview",
            "diff",
            "destroy",
            "refresh",
            "outputs",
        ]

    @pytest.mark.parametrize("action", list(StackAction))
    def test_parse_round_trips(self, action: StackAction):
        assert StackAction.parse(action.value) is action

    @pytest.mark.parametrize("verb", ["up", "stack", "", "Deploy"])
    def test_parse_unknown_raises(self, verb: str):
        with pytest.raises(RunnerError, match="Unknown action") as _info:
            StackAction.parse(verb)
        assert "deploy, preview, diff, destroy, refresh, outputs" in str(_info.value)

    @pytest.mark.parametrize(
        ("action", "scoped"),
        [
            (StackAction.DEPLOY, True),
            (StackAction.PREVIEW, True),
            (StackAction.DIFF, True),
            (StackAction.DESTROY, True),
            (StackAction.REFRESH, True),
            (StackAction.OUTPUTS, False),
        ],
    )
    def test_scoped(self, action: StackAction, scoped: bool):
        assert action.scoped is scoped
