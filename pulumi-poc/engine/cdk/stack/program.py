from __future__ import annotations

import importlib
import os
import sys
from collections.abc import Mapping
from pathlib import Path

import aws_cdk as cdk

from engine.cdk._errors import CdkError
from engine.cdk.command import ENV_ACCOUNT, ENV_MODULE, ENV_PLATFORM
from workspace import StackContext

from .framework import StackFramework


class StackProgram:
    """
    Entry of a CDK app: builds the module's stack and synthesizes it.

    Args:
    ----------
    stack_class (type[StackFramework]):
        The module's concrete stack; the engine never imports a module itself
    context (StackContext | None):
        The stack context; read from the codes `CdkCommand` puts in the environment when None

    Methods:
    ----------
    from_module (StackProgram):
        e.g. `StackProgram.from_module(Path(__file__).parent).run()`; imports
        `<module name>.module` as a package, so the module's code uses relative imports
    context_from_env (StackContext):
        The context of the codes in `DL_PLATFORM`, `DL_ACCOUNT` and `DL_MODULE`
    run (cdk.App):
        Injects the dotenv into the process, builds the stack and synthesizes the app

    """

    def __init__(
        self,
        stack_class: type[StackFramework],
        context: StackContext | None = None,
    ) -> None:
        self.stack_class: type[StackFramework] = stack_class
        self.context: StackContext | None = context

    @classmethod
    def from_module(
        cls,
        home: str | Path,
        context: StackContext | None = None,
    ) -> StackProgram:
        _home: Path = Path(home).resolve()
        _root: str = str(_home.parent)
        # The directory above the module makes `<module name>` an importable package
        if _root not in sys.path:
            sys.path.insert(0, _root)
        _module = importlib.import_module(f"{_home.name}.module")
        return cls(_module.Stack, context)

    @staticmethod
    def context_from_env(
        environ: Mapping[str, str] | None = None,
    ) -> StackContext:
        _environ: Mapping[str, str] = os.environ if environ is None else environ
        _names: list[str] = [ENV_PLATFORM, ENV_ACCOUNT, ENV_MODULE]
        _missing: list[str] = [_n for _n in _names if not _environ.get(_n)]
        if _missing:
            _msg: str = f"{', '.join(_missing)} not set: run the app with make, not directly"
            raise CdkError(_msg)
        return StackContext.from_workspace(
            platform=_environ[ENV_PLATFORM],
            account=_environ[ENV_ACCOUNT],
            module=_environ[ENV_MODULE],
        )

    def run(self) -> cdk.App:
        if self.context is None:
            self.context = self.context_from_env()

        # Inject environment variables from the context's .env file into the current process
        self.context.inject_dotenv()
        _app = cdk.App()
        self.stack_class(_app, self.context)
        _app.synth()
        return _app
