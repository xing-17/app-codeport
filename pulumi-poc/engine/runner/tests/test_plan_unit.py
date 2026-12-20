from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import pytest

from engine._test._fakes import FakeWorkspace
from engine.pulumi import command as command_module
from engine.pulumi.bootstrap import BootstrapError
from engine.runner import RunnerError, StackPlan
from engine.runner import __main__ as cli
from workspace import NotFoundError, Workspace


class _Pulumi:
    """Stands in for the `pulumi` executable; records the stack of every call."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, fail_on: str | None = None) -> None:
        self.calls: list[list[str]] = []
        self._fail_on = fail_on
        monkeypatch.setattr(command_module.shutil, "which", lambda _: "/bin/pulumi")
        monkeypatch.setattr(command_module.subprocess, "run", self._run)

    def _run(self, argv: list[str], **_: Any) -> Any:
        self.calls.append(argv)
        return SimpleNamespace(returncode=5 if argv[4] == self._fail_on else 0)

    @property
    def stacks(self) -> list[str]:
        return [_argv[4] for _argv in self.calls]


@pytest.fixture
def workspace(monkeypatch: pytest.MonkeyPatch) -> FakeWorkspace:
    _workspace = FakeWorkspace()
    monkeypatch.setattr(Workspace, "load", lambda: _workspace)
    return _workspace


def _stacks(plan: StackPlan) -> list[str]:
    return [_c.coord.module for _c in plan.runners]


class TestPlan:
    @pytest.mark.parametrize(
        ("verb", "upstream", "downstream", "expected"),
        [
            ("up", False, False, ["storage"]),
            ("up", True, False, ["network", "storage"]),
            ("up", False, True, ["storage", "app"]),
            ("up", True, True, ["network", "storage", "app"]),
            ("destroy", False, False, ["storage"]),
            ("destroy", True, False, ["storage", "network"]),
            ("destroy", False, True, ["app", "storage"]),
            ("destroy", True, True, ["app", "storage", "network"]),
            ("preview", True, True, ["network", "storage", "app"]),
            ("refresh", False, True, ["storage", "app"]),
        ],
    )
    def test_order(self, verb: str, upstream: bool, downstream: bool, expected: list[str]):
        _plan = StackPlan(
            "dl",
            "prod",
            "storage",
            [verb],
            upstream=upstream,
            downstream=downstream,
            workspace=FakeWorkspace(),  # type: ignore[arg-type]
        )
        assert _stacks(_plan) == expected

    def test_upstream_is_transitive(self):
        _plan = StackPlan(
            "dl",
            "prod",
            "app",
            ["up"],
            upstream=True,
            workspace=FakeWorkspace(),  # type: ignore[arg-type]
        )
        assert _stacks(_plan) == ["network", "storage", "app"]

    @pytest.mark.parametrize("verb", ["stack", "login"])
    def test_scope_flags_reject_other_commands(self, verb: str):
        with pytest.raises(RunnerError, match="only apply to"):
            StackPlan(
                "dl",
                "prod",
                "storage",
                [verb, "output"],
                upstream=True,
                workspace=FakeWorkspace(),  # type: ignore[arg-type]
            )

    def test_other_commands_still_run_without_flags(self):
        _plan = StackPlan(
            "dl",
            "prod",
            "storage",
            ["stack", "output"],
            workspace=FakeWorkspace(),  # type: ignore[arg-type]
        )
        assert _stacks(_plan) == ["storage"]

    def test_unknown_module_raises(self):
        with pytest.raises(NotFoundError, match="Module"):
            StackPlan("dl", "prod", "x", ["up"], workspace=FakeWorkspace())  # type: ignore[arg-type]


class TestPlanRun:
    def test_runs_every_stack_in_order(self, monkeypatch: pytest.MonkeyPatch):
        _pulumi = _Pulumi(monkeypatch)
        _plan = StackPlan(
            "dl",
            "prod",
            "storage",
            ["up", "--yes"],
            upstream=True,
            downstream=True,
            workspace=FakeWorkspace(),  # type: ignore[arg-type]
        )
        assert _plan.run() == 0
        assert _pulumi.stacks == [
            "dl-prod-network-stack",
            "dl-prod-storage-stack",
            "dl-prod-app-stack",
        ]
        assert all(_argv[-2:] == ["up", "--yes"] for _argv in _pulumi.calls)

    def test_stops_at_the_first_failure(self, monkeypatch: pytest.MonkeyPatch):
        _pulumi = _Pulumi(monkeypatch, fail_on="dl-prod-storage-stack")
        _plan = StackPlan(
            "dl",
            "prod",
            "storage",
            ["up"],
            upstream=True,
            downstream=True,
            workspace=FakeWorkspace(),  # type: ignore[arg-type]
        )
        assert _plan.run() == 5
        assert _pulumi.stacks == ["dl-prod-network-stack", "dl-prod-storage-stack"]


class TestMain:
    @pytest.fixture(autouse=True)
    def _patch(self, workspace: FakeWorkspace, monkeypatch: pytest.MonkeyPatch):
        self.pulumi = _Pulumi(monkeypatch)

    def test_passes_args_through(self):
        assert cli.main(["-P", "dl", "-A", "prod", "-M", "storage", "up", "--yes"]) == 0
        assert self.pulumi.calls[0][-2:] == ["up", "--yes"]

    def test_downstream_flag(self):
        _argv = ["-P", "dl", "-A", "prod", "-M", "storage", "--downstream", "destroy"]
        assert cli.main(_argv) == 0
        assert self.pulumi.stacks == ["dl-prod-app-stack", "dl-prod-storage-stack"]

    def test_scope_flag_on_another_command_returns_1(self, capsys: pytest.CaptureFixture[str]):
        _argv = ["-P", "dl", "-A", "prod", "-M", "storage", "--upstream", "stack", "output"]
        assert cli.main(_argv) == 1
        assert "only apply to" in capsys.readouterr().err
        assert self.pulumi.calls == []

    def test_unknown_code_returns_1(self, capsys: pytest.CaptureFixture[str]):
        assert cli.main(["-P", "dl", "-A", "x", "-M", "storage", "up"]) == 1
        assert "run failed" in capsys.readouterr().err

    def test_empty_code_is_a_usage_error(self):
        with pytest.raises(SystemExit):
            cli.main(["-P", "dl", "-A", "", "-M", "storage", "up"])

    def test_missing_command_is_a_usage_error(self):
        with pytest.raises(SystemExit):
            cli.main(["-P", "dl", "-A", "prod", "-M", "storage"])


def test_bootstrap_error_is_reported(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
):
    def _raise(*_: Any, **__: Any) -> Any:
        raise BootstrapError("bad bucket")

    monkeypatch.setattr(cli, "StackPlan", _raise)
    assert cli.main(["-P", "dl", "-A", "prod", "-M", "storage", "up"]) == 1
    assert "bad bucket" in capsys.readouterr().err
