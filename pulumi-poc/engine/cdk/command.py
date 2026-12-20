from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import ClassVar

from workspace import StackCoord, Workspace

from ._errors import CdkError


class CdkCommand:
    """
    Placeholder of the AWS CDK engine: resolves the stack, runs nothing yet.

    Args:
    ----------
    platform (str), account (str), module (str):
        Codes in `platform.yml`, `account.yml` and `module.yml`
    workspace (Workspace | None):
        Defaults to `Workspace.load()`

    Attributes:
    ----------
    coord (StackCoord):
        The stack
    cwd (Path):
        The module directory

    Raises:
    ----------
    NotFoundError:
        A code is unknown
    CdkError:
        `run` is called, the engine is not implemented

    """

    engine: ClassVar[str] = "cdk"

    def __init__(
        self,
        platform: str,
        account: str,
        module: str,
        *,
        workspace: Workspace | None = None,
    ) -> None:
        _workspace: Workspace = workspace or Workspace.load()
        _platform = _workspace.get_platform(platform)
        _account = _platform.get_account(account)
        _module = _platform.get_module(module)

        self.coord: StackCoord = StackCoord(
            platform=_platform.code,
            account=_account.code,
            module=_module.code,
        )
        self.cwd: Path = _module.homepath

    def run(
        self,
        args: Sequence[str],
    ) -> int:
        _msg: str = "the cdk engine is not implemented yet"
        raise CdkError(_msg)
