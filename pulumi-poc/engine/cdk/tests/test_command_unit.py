from __future__ import annotations

from pathlib import Path

import pytest

from engine._test._fakes import FakeWorkspace
from engine.cdk import CdkCommand, CdkError
from engine.runner import RunnerError
from workspace import NotFoundError, StackCoord


def _command(module: str = "storage") -> CdkCommand:
    return CdkCommand("dl", "prod", module, workspace=FakeWorkspace())  # type: ignore[arg-type]


class TestCdkCommand:
    def test_engine(self):
        assert CdkCommand.engine == "cdk"

    def test_resolves_the_stack(self):
        _command_ = _command()
        assert _command_.coord == StackCoord(platform="dl", account="prod", module="storage")
        assert _command_.cwd == Path("/app/modules/storage")

    @pytest.mark.parametrize(("account", "module"), [("x", "storage"), ("prod", "x")])
    def test_unknown_code_raises(self, account: str, module: str):
        with pytest.raises(NotFoundError):
            CdkCommand("dl", account, module, workspace=FakeWorkspace())  # type: ignore[arg-type]

    def test_run_is_not_implemented(self):
        with pytest.raises(CdkError, match="not implemented"):
            _command().run(["up"])

    def test_error_is_a_runner_error(self):
        assert issubclass(CdkError, RunnerError)
