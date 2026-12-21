from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar, Protocol

from workspace import StackCoord, Workspace

from ._errors import RunnerError
from .action import StackAction


class StackRunner(Protocol):
    """
    What the IaC CLI of one engine (Pulumi, CDK) must offer for one stack.

    Attributes:
    ----------
    engine (str):
        `pulumi` or `cdk`
    actions (frozenset[StackAction]):
        The actions the engine can run; a plan refuses the others before running anything
    coord (StackCoord):
        The stack
    cwd (Path):
        The module directory

    """

    engine: ClassVar[str]
    actions: ClassVar[frozenset[StackAction]]
    coord: StackCoord
    cwd: Path

    def run(
        self,
        args: Sequence[str],
    ) -> int:
        """Run the action `args[0]` with the options `args[1:]` on the stack and return its exit code."""
        ...


def runner_for(
    platform: str,
    account: str,
    module: str,
    *,
    workspace: Workspace | None = None,
) -> StackRunner:
    """
    The runner of the engine named by `engine` in the module's `module.yml`.

    Raises:
    ----------
    NotFoundError:
        A code is unknown
    RunnerError:
        The engine is not one this function dispatches

    """
    _workspace: Workspace = workspace or Workspace.load()
    _module = _workspace.get_platform(platform).get_module(module)
    _engine: str = _module.profile.engine

    # Imported here: the engine packages import `RunnerError` from this package
    if _engine == "pulumi":
        from engine.pulumi import PulumiCommand

        return PulumiCommand(platform, account, module, workspace=_workspace)
    if _engine == "cdk":
        from engine.cdk import CdkCommand

        return CdkCommand(platform, account, module, workspace=_workspace)
    _msg: str = f"Module '{module}' has unknown engine '{_engine}'"
    raise RunnerError(_msg)
