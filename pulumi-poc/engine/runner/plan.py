from __future__ import annotations

import sys
from collections.abc import Sequence

from workspace import Platform, Workspace

from ._errors import RunnerError
from .action import StackAction
from .runner import StackRunner, runner_for


class StackPlan:
    """
    A `StackAction` run on a module's stack and, if asked, on the stacks around it.

    The stacks are those of the module's upstreams and downstreams in the same
    account, in deploy order (upstreams first); `destroy` runs in reverse.
    Stops at the first stack that fails. Each stack is run by the engine its
    module names, so one plan may use both engines.

    Args:
    ----------
    platform (str), account (str), module (str):
        Codes in `platform.yml`, `account.yml` and `module.yml`
    args (Sequence[str]):
        The action and its options, e.g. `["deploy", "--yes"]`
    upstream (bool), downstream (bool):
        Also run on all modules the module depends on / that depend on it
    workspace (Workspace | None):
        Defaults to `Workspace.load()`

    Attributes:
    ----------
    action (StackAction):
        The action, the first of `args`
    runners (list[StackRunner]):
        One per stack, in run order

    Raises:
    ----------
    RunnerError:
        The action is unknown, `upstream` or `downstream` is set for an action
        that is not `scoped`, or the engine of a stack does not support it
    NotFoundError:
        A code is unknown

    """

    def __init__(
        self,
        platform: str,
        account: str,
        module: str,
        args: Sequence[str],
        *,
        upstream: bool = False,
        downstream: bool = False,
        workspace: Workspace | None = None,
    ) -> None:
        self.args: list[str] = list(args)
        self.action: StackAction = StackAction.parse(self.args[0] if self.args else "")
        if (upstream or downstream) and not self.action.scoped:
            _scoped: str = ", ".join(_a.value for _a in StackAction if _a.scoped)
            _msg: str = f"--upstream/--downstream only apply to {_scoped}"
            raise RunnerError(_msg)

        _workspace: Workspace = workspace or Workspace.load()
        _platform: Platform = _workspace.get_platform(platform)
        _modules = _platform.modules_graph.select(
            module,
            upstream=upstream,
            downstream=downstream,
        )
        if self.action is StackAction.DESTROY:
            _modules.reverse()

        self.runners: list[StackRunner] = []
        for _m in _modules:
            _runner = runner_for(
                platform=platform,
                account=account,
                module=_m.code,
                workspace=_workspace,
            )
            # Checked for every stack before the first one runs
            if self.action not in _runner.actions:
                _msg: str = (
                    f"The {_runner.engine} engine of module '{_m.code}' "
                    f"does not support '{self.action}'"
                )
                raise RunnerError(_msg)
            self.runners.append(_runner)

    def run(self) -> int:
        """Run the action on every stack in order and return the first non-zero exit code."""
        _verb: str = self.action.value
        if len(self.runners) > 1:
            _names: str = ", ".join(_r.coord.stackname for _r in self.runners)
            print(f"{_verb} plan: {_names}", file=sys.stderr)
        for _runner in self.runners:
            print(
                f"{_runner.engine} {_verb} {_runner.coord.stackname} ({_runner.cwd})",
                file=sys.stderr,
            )
            _code: int = _runner.run(self.args)
            if _code != 0:
                return _code
        return 0
