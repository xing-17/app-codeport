from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import ClassVar

import boto3
import yaml
from botocore.exceptions import BotoCoreError, ClientError

from engine.runner.action import StackAction
from workspace import StackCoord, Workspace

from ._errors import CdkError
from .naming import resolve_stack_name
from .outputs import fetch_outputs

# The codes of the stack, for the app that `cdk` starts
ENV_PLATFORM = "DL_PLATFORM"
ENV_ACCOUNT = "DL_ACCOUNT"
ENV_MODULE = "DL_MODULE"

# CDK words for each action that has a CLI command; `OUTPUTS` is read from CloudFormation
_COMMANDS: Mapping[StackAction, str] = {
    StackAction.DEPLOY: "deploy",
    StackAction.PREVIEW: "diff",
    StackAction.DIFF: "diff",
    StackAction.DESTROY: "destroy",
}


class CdkCommand:
    """
    The AWS CDK CLI aimed at one stack, resolved from platform, account and module codes.

    The module owns how its app is started: with a `cdk.json` in the module
    directory `cdk` reads the app command and the context from it; without one,
    `app.py` is the app. The app builds its stack from the codes in `env`.
    `outputs` is read from CloudFormation, the other actions run `cdk`.
    The account of the credentials must be the account of the stack.

    A module with an `environment.yml` runs in that conda environment, so the
    interpreter and the `cdk` of the app come from it; run it from the module
    directory (`make deploy A=dev`).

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
    account_id (str), region (str):
        The account of the stack
    stack_name (str):
        The CloudFormation stack name, see `resolve_stack_name`
    env (dict[str, str]):
        Environment of the `cdk` process, property

    Raises:
    ----------
    NotFoundError:
        A code is unknown
    CdkError:
        The stack name is invalid, or `run` is not in the module's conda
        environment, cannot find `cdk` or the app, is given an option it cannot
        pass on, or finds the credentials in another account

    """

    engine: ClassVar[str] = "cdk"

    # CDK has no command that refreshes state
    actions: ClassVar[frozenset[StackAction]] = frozenset(StackAction) - {StackAction.REFRESH}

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
        self.account_id: str = _account.profile.account
        self.region: str = _account.profile.region

        _cdk = _module.profile.cdk
        self.stack_name: str = resolve_stack_name(
            self.coord,
            account_id=self.account_id,
            region=self.region,
            template=_cdk.stack_name if _cdk else None,
        )

    @property
    def env(self) -> dict[str, str]:
        _env: dict[str, str] = dict(os.environ)
        _env.update(
            {
                ENV_PLATFORM: self.coord.platform,
                ENV_ACCOUNT: self.coord.account,
                ENV_MODULE: self.coord.module,
                # The account of the stack decides, not whatever the shell has set
                "CDK_DEFAULT_ACCOUNT": self.account_id,
                "CDK_DEFAULT_REGION": self.region,
                "AWS_REGION": self.region,
                "AWS_DEFAULT_REGION": self.region,
            }
        )
        return _env

    def argv(
        self,
        args: Sequence[str],
        *,
        executable: str = "cdk",
    ) -> list[str]:
        """
        The `cdk` command line of the action `args[0]` with the options `args[1:]`.

        The options are passed on as they are; `--yes` means the same to `cdk`.
        `--app` is added only when the module has no `cdk.json`.
        Raises `CdkError` for `outputs`, which is not a CLI command, and
        `RunnerError` for an unknown action.

        """
        _action: StackAction = StackAction.parse(args[0] if args else "")
        if _action not in _COMMANDS:
            _msg: str = f"'{_action}' is not run by the cdk CLI"
            raise CdkError(_msg)

        _extra: list[str] = []
        if not (self.cwd / "cdk.json").is_file():
            _extra.extend(["--app", shlex.join([sys.executable, str(self.cwd / "app.py")])])
        if _COMMANDS[_action] == "diff":
            # Whether a diff exits 1 depends on the CDK version; a diff is not a failure
            _extra.append("--no-fail")

        return [
            executable,
            _COMMANDS[_action],
            self.stack_name,
            *_extra,
            *args[1:],
        ]

    def run(
        self,
        args: Sequence[str],
    ) -> int:
        """Run the action `args[0]` on the stack and return the exit code."""
        _action: StackAction = StackAction.parse(args[0] if args else "")
        if _action is StackAction.OUTPUTS:
            return self._outputs(args[1:])

        _argv: list[str] = self.argv(args, executable=self._executable())
        self._check_environment()
        _entry: list[Path] = [self.cwd / "cdk.json", self.cwd / "app.py"]
        if not any(_p.is_file() for _p in _entry):
            _msg: str = f"{self.cwd} has neither cdk.json nor app.py, a cdk module needs one"
            raise CdkError(_msg)
        self._check_account()
        return subprocess.run(  # noqa: S603
            _argv,
            env=self.env,
            cwd=self.cwd,
            check=False,
        ).returncode

    def _outputs(
        self,
        options: Sequence[str],
    ) -> int:
        # CloudFormation outputs hold no secrets, so `--show-secrets` has nothing to show
        _unknown: list[str] = [_o for _o in options if _o != "--show-secrets"]
        if _unknown:
            _msg: str = f"outputs does not take {', '.join(_unknown)}"
            raise CdkError(_msg)
        self._check_account()
        _outputs: dict[str, str] = fetch_outputs(self.stack_name, self.region)
        print(json.dumps(_outputs, indent=2, sort_keys=True))
        return 0

    def _check_environment(self) -> None:
        _file: Path = self.cwd / "environment.yml"
        if not _file.is_file():
            return
        _wanted = (yaml.safe_load(_file.read_text(encoding="utf-8")) or {}).get("name")
        if _wanted and os.environ.get("CONDA_DEFAULT_ENV") != _wanted:
            _msg: str = (
                f"Module '{self.coord.module}' runs in the conda environment '{_wanted}': "
                f"run it from {self.cwd} with make"
            )
            raise CdkError(_msg)

    def _executable(self) -> str:
        # The `cdk` pinned in the app's `node_modules` wins over one on PATH
        for _parent in self.cwd.parents:
            _local: Path = _parent / "node_modules" / ".bin" / "cdk"
            if _local.is_file():
                return str(_local)
        _found: str | None = shutil.which("cdk")
        if _found is None:
            _msg: str = "the `cdk` executable is not found, run `npm ci` in the app root"
            raise CdkError(_msg)
        return _found

    def _check_account(self) -> None:
        try:
            _identity = boto3.client("sts", region_name=self.region).get_caller_identity()
        except (BotoCoreError, ClientError) as e:
            _msg: str = f"Cannot tell which account the credentials belong to: {e}"
            raise CdkError(_msg) from e
        if _identity["Account"] != self.account_id:
            _msg: str = (
                f"The credentials are for account {_identity['Account']}, "
                f"but stack '{self.stack_name}' is in account {self.account_id}"
            )
            raise CdkError(_msg)
