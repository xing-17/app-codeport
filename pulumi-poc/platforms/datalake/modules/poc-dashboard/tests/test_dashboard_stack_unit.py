import importlib
import json

from engine.pulumi.stack.testing import StackTestCase

Stack = importlib.import_module("poc-dashboard.module").Stack


class TestPocDashboardStack(StackTestCase):
    module = "poc-dashboard"
    upstream_modules = ("poc-compute",)
    stack_references = {
        "organization/poc-compute/dl-prod-poc-compute-stack": {
            "states/list": [
                {"key": "1", "name": "dl-pulumi-poc-compute-states-1", "arn": "arn:states:1"},
                {"key": "2", "name": "dl-pulumi-poc-compute-states-2", "arn": "arn:states:2"},
            ]
        }
    }

    def test_creates_dashboard_named_after_states(self):
        self.build(Stack)
        _dash = self.resource("dashboard/states", "aws:cloudwatch/dashboard:Dashboard")
        assert _dash.inputs["dashboardName"] == "dl-pulumi-poc-compute-states"

    def test_one_block_of_widgets_per_state_machine(self):
        self.build(Stack)
        _dash = self.resource("dashboard/states", "aws:cloudwatch/dashboard:Dashboard")
        _widgets = json.loads(_dash.inputs["dashboardBody"])["widgets"]
        assert len(_widgets) == 6
        _body = _dash.inputs["dashboardBody"]
        assert "arn:states:1" in _body
        assert "arn:states:2" in _body
