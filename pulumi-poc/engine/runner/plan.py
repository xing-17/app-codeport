from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import ClassVar

from workspace import Platform, Workspace

from ._errors import RunnerError
from .runner import StackRunner, runner_for


class StackPlan:
    """
    A command run on a module's stack and, if asked, on the stacks around it.

    The stacks are those of the module's upstreams and downstreams in the same
    account, in deploy order (upstreams first); `destroy` runs in reverse.
    Stops at the first stack that fails. Each stack is run by the engine its
    module names; the stacks of one plan must share one engine.

    Args:
    ----------
    platform (str), account (str), module (str):
        Codes in `platform.yml`, `account.yml` and `module.yml`
    args (Sequence[str]):
        CLI arguments, e.g. `["up", "--yes"]`
    upstream (bool), downstream (bool):
        Also run on all modules the module depends on / that depend on it
    workspace (Workspace | None):
        Defaults to `Workspace.load()`

    Attributes:
    ----------
    runners (list[StackRunner]):
        One per stack, in run order

    Raises:
    ----------
    RunnerError:
        `upstream` or `downstream` is set for a command not in `scoped`,
        or the stacks of the plan use different engines
    NotFoundError:
        A code is unknown

    """

    scoped: ClassVar[tuple[str, ...]] = (
        "up",
        "destroy",
        "preview",
        "refresh",
    )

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
        _verb: str = self.args[0] if self.args else ""
        if (upstream or downstream) and _verb not in self.scoped:
            _scope_repr: str = ", ".join(self.scoped)
            _msg: str = f"--upstream/--downstream only apply to {_scope_repr}"
            raise RunnerError(_msg)

        _workspace: Workspace = workspace or Workspace.load()
        _platform: Platform = _workspace.get_platform(platform)
        _modules = _platform.modules_graph.select(
            module,
            upstream=upstream,
            downstream=downstream,
        )
        if _verb == "destroy":
            _modules.reverse()

        self.runners: list[StackRunner] = []
        for _m in _modules:
            _runner = runner_for(
                platform=platform,
                account=account,
                module=_m.code,
                workspace=_workspace,
            )
            self.runners.append(_runner)

        _engines: set[str] = {_r.engine for _r in self.runners}
        if len(_engines) > 1:
            _expr: str = ", ".join(sorted(_engines))
            _msg: str = f"A plan cannot mix engines: {_expr}"
            raise RunnerError(_msg)

    def run(self) -> int:
        """Run the command on every stack in order and return the first non-zero exit code."""
        _verb: str = self.args[0]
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
