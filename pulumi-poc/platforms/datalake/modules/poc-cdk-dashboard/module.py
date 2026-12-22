import json

from constructs import Construct

from engine.cdk.stack import StackFramework
from workspace import StackContext

from .components.dashboard.infra import DashboardUnit


class Stack(StackFramework):
    def __init__(
        self,
        scope: Construct,
        context: StackContext,
    ) -> None:
        super().__init__(scope, context)

        # One block of widgets per state machine that poc-cdk-compute lists
        _states: list[dict[str, str]] = json.loads(self.upstream("poc-cdk-compute")["StatesList"])
        self.dashboard_unit = DashboardUnit(self, "Dashboard", context, _states)
