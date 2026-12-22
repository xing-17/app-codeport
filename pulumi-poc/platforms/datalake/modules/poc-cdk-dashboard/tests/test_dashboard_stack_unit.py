import importlib
import json

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Template

from workspace import StackContext

Stack = importlib.import_module("poc-cdk-dashboard.module").Stack

_STATES = [
    {"key": "1", "name": "dl-poc-cdk-compute-states-1", "arn": "arn:states:1"},
    {"key": "2", "name": "dl-poc-cdk-compute-states-2", "arn": "arn:states:2"},
]


@pytest.fixture(scope="module")
def template() -> Template:
    _patch = pytest.MonkeyPatch()
    # No AWS: the upstream stack is a dict
    _patch.setattr(
        "engine.cdk.stack.framework.fetch_outputs",
        lambda stack_name, region: {"StatesList": json.dumps(_STATES)},
    )
    try:
        _context = StackContext.from_workspace("dl", "dev", "poc-cdk-dashboard")
        return Template.from_stack(Stack(cdk.App(), _context))
    finally:
        _patch.undo()


class TestPocCdkDashboardStack:
    def test_creates_dashboard_named_after_states(self, template: Template):
        template.has_resource_properties(
            "AWS::CloudWatch::Dashboard", {"DashboardName": "dl-poc-cdk-compute-states"}
        )

    def test_one_block_of_widgets_per_state_machine(self, template: Template):
        _dash = next(iter(template.find_resources("AWS::CloudWatch::Dashboard").values()))
        _body = json.dumps(_dash["Properties"]["DashboardBody"])
        assert _body.count('\\"type\\":\\"text\\"') == 2
        assert _body.count('\\"type\\":\\"metric\\"') == 4
        assert "arn:states:1" in _body
        assert "arn:states:2" in _body
