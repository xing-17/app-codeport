from aws_cdk import Duration
from aws_cdk import aws_cloudwatch as cloudwatch
from constructs import Construct

from workspace import StackContext

_EXECUTIONS = ("ExecutionsStarted", "ExecutionsSucceeded", "ExecutionsFailed", "ExecutionsTimedOut")
_PERIOD = Duration.minutes(5)


class DashboardUnit(Construct):
    """
    One CloudWatch dashboard with a block of widgets per state machine given: execution
    counts and execution time. The state machines come from the upstream module, so a new
    one there gets its widgets here without any change.

    """

    def __init__(
        self,
        scope: Construct,
        construct_id: str,
        context: StackContext,
        states: list[dict[str, str]],
    ) -> None:
        super().__init__(scope, construct_id)
        self.dashboard_name: str = f"{context.stackcoord.platform}-poc-cdk-compute-states"

        self.dashboard = cloudwatch.Dashboard(
            self,
            "Dashboard",
            dashboard_name=self.dashboard_name,
        )
        for _state in states:
            _dimension: dict[str, str] = {"StateMachineArn": _state["arn"]}
            self.dashboard.add_widgets(
                cloudwatch.TextWidget(markdown=f"### {_state['name']}", width=24, height=1),
            )
            self.dashboard.add_widgets(
                cloudwatch.GraphWidget(
                    title="Executions",
                    width=12,
                    height=6,
                    left=[
                        cloudwatch.Metric(
                            namespace="AWS/States",
                            metric_name=_m,
                            dimensions_map=_dimension,
                            statistic="Sum",
                            period=_PERIOD,
                        )
                        for _m in _EXECUTIONS
                    ],
                ),
                cloudwatch.GraphWidget(
                    title="Execution time (ms)",
                    width=12,
                    height=6,
                    left=[
                        cloudwatch.Metric(
                            namespace="AWS/States",
                            metric_name="ExecutionTime",
                            dimensions_map=_dimension,
                            statistic=_stat,
                            period=_PERIOD,
                        )
                        for _stat in ("Average", "Maximum")
                    ],
                ),
            )
