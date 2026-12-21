from __future__ import annotations

import pytest

from engine._test._fakes import FakeWorkspace
from engine.cdk import CdkCommand
from engine.pulumi import PulumiCommand
from engine.runner import RunnerError, StackPlan, runner_for


class TestRunnerFor:
    def test_pulumi_is_the_default(self):
        _runner = runner_for("dl", "prod", "storage", workspace=FakeWorkspace())  # type: ignore[arg-type]
        assert isinstance(_runner, PulumiCommand)
        assert _runner.engine == "pulumi"

    def test_cdk_module_gets_the_cdk_runner(self):
        _workspace = FakeWorkspace({"storage": "cdk"})
        _runner = runner_for("dl", "prod", "storage", workspace=_workspace)  # type: ignore[arg-type]
        assert isinstance(_runner, CdkCommand)
        assert _runner.coord.stackname == "dl-prod-storage-stack"

    def test_unknown_engine_raises(self):
        _workspace = FakeWorkspace({"storage": "terraform"})
        with pytest.raises(RunnerError, match="unknown engine 'terraform'"):
            runner_for("dl", "prod", "storage", workspace=_workspace)  # type: ignore[arg-type]


class TestPlanEngines:
    def test_all_cdk_plan_is_built(self):
        _workspace = FakeWorkspace({"network": "cdk", "storage": "cdk", "app": "cdk"})
        _plan = StackPlan(
            "dl",
            "prod",
            "storage",
            ["deploy"],
            upstream=True,
            downstream=True,
            workspace=_workspace,  # type: ignore[arg-type]
        )
        assert [_r.engine for _r in _plan.runners] == ["cdk", "cdk", "cdk"]

    def test_mixed_engines_share_one_plan(self):
        _workspace = FakeWorkspace({"network": "cdk"})
        _plan = StackPlan(
            "dl",
            "prod",
            "storage",
            ["deploy"],
            upstream=True,
            workspace=_workspace,  # type: ignore[arg-type]
        )
        assert [_r.engine for _r in _plan.runners] == ["cdk", "pulumi"]

    def test_action_the_engine_lacks_is_refused_up_front(self):
        _workspace = FakeWorkspace({"network": "cdk"})
        with pytest.raises(
            RunnerError, match="cdk engine of module 'network' does not support 'refresh'"
        ):
            StackPlan(
                "dl",
                "prod",
                "storage",
                ["refresh"],
                upstream=True,
                workspace=_workspace,  # type: ignore[arg-type]
            )

    def test_mixed_engines_outside_the_selection_are_fine(self):
        _workspace = FakeWorkspace({"network": "cdk"})
        _plan = StackPlan("dl", "prod", "storage", ["deploy"], workspace=_workspace)  # type: ignore[arg-type]
        assert [_r.engine for _r in _plan.runners] == ["pulumi"]
