import json
from typing import Any

import pulumi
from pulumi_aws import cloudwatch

from engine.pulumi.stack import StackComponent, StackFramework

_EXECUTIONS = ("ExecutionsStarted", "ExecutionsSucceeded", "ExecutionsFailed", "ExecutionsTimedOut")


class DashboardUnit(StackComponent):
    """
    One CloudWatch dashboard with a block of widgets per state machine given: execution counts
    and execution time. The state machines come from the upstream module, so a new one there
    gets its widgets here without any change.

    """

    def __init__(
        self,
        stack: StackFramework,
        states: pulumi.Input[list[dict[str, str]]],
        name: str = "dashboard",
    ) -> None:
        super().__init__(stack, name)
        self.dashboard_name: str = f"{self.context.stackcoord.platform}-pulumi-poc-compute-states"

        self.dashboard = cloudwatch.Dashboard(
            "dashboard/states",
            dashboard_name=self.dashboard_name,
            dashboard_body=pulumi.Output.from_input(states).apply(
                lambda _s: self.build_body(_s, self.context.region)
            ),
            opts=self.opts(),
        )

        self.outputs["dashboard/states/name"] = self.dashboard.dashboard_name
        self.done()

    @staticmethod
    def build_body(
        states: list[dict[str, str]],
        region: str,
    ) -> str:
        _widgets: list[dict[str, Any]] = []
        for _row, _state in enumerate(states):
            _y: int = _row * 7
            _dimension: list[str] = ["StateMachineArn", _state["arn"]]
            _widgets.append(
                {
                    "type": "text",
                    "x": 0,
                    "y": _y,
                    "width": 24,
                    "height": 1,
                    "properties": {"markdown": f"### {_state['name']}"},
                }
            )
            _widgets.append(
                {
                    "type": "metric",
                    "x": 0,
                    "y": _y + 1,
                    "width": 12,
                    "height": 6,
                    "properties": {
                        "title": "Executions",
                        "region": region,
                        "view": "timeSeries",
                        "stat": "Sum",
                        "period": 300,
                        "metrics": [["AWS/States", _m, *_dimension] for _m in _EXECUTIONS],
                    },
                }
            )
            _widgets.append(
                {
                    "type": "metric",
                    "x": 12,
                    "y": _y + 1,
                    "width": 12,
                    "height": 6,
                    "properties": {
                        "title": "Execution time (ms)",
                        "region": region,
                        "view": "timeSeries",
                        "period": 300,
                        "metrics": [
                            ["AWS/States", "ExecutionTime", *_dimension, {"stat": "Average"}],
                            ["AWS/States", "ExecutionTime", *_dimension, {"stat": "Maximum"}],
                        ],
                    },
                }
            )
        return json.dumps({"widgets": _widgets})
