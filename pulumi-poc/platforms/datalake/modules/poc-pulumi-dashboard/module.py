from engine.pulumi.stack import StackContext, StackFramework

from .components.dashboard.infra import DashboardUnit


class Stack(StackFramework):
    def __init__(
        self,
        context: StackContext,
    ) -> None:
        super().__init__(context)

        # One block of widgets per state machine that poc-pulumi-compute lists
        _states = self.upstream("poc-pulumi-compute").require("states/list")
        self.dashboard_unit = DashboardUnit(self, _states)
