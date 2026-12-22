from __future__ import annotations

from typing import Any

import aws_cdk as cdk
from constructs import Construct

from engine.cdk.naming import resolve_stack_name
from engine.cdk.outputs import fetch_outputs
from workspace import StackContext


class StackFramework(cdk.Stack):
    """
    Base of a CDK module's stack: its CloudFormation name, account, region and tags come from the context.

    It is a convenience, not a requirement: a module may build its own `cdk.Stack`
    as long as its name is `resolve_stack_name(...)`, because `cdk` picks the stack by name.

    Args:
    ----------
    scope (Construct):
        The app
    context (StackContext):
        The stack context
    **kwargs:
        Passed on to `cdk.Stack`; `synthesizer` defaults to `CliCredentialsStackSynthesizer`

    Attributes:
    ----------
    context (StackContext):
        Read-only configuration of this stack: `get_resources`, `region` ...

    Methods:
    ----------
    upstream (dict[str, str]):
        The outputs of a deployed upstream module's stack, e.g. `self.upstream("storage")`

    Example:
    ----------
        ```python
        # module.py: the one concrete stack of a module, imported as `<module name>.module`
        class Stack(StackFramework):
            def __init__(self, scope: Construct, context: StackContext) -> None:
                super().__init__(scope, context)
                s3.Bucket(self, "Bucket")


        # app.py
        from pathlib import Path

        from engine.cdk.stack import StackProgram

        StackProgram.from_module(Path(__file__).parent).run()
        ```

    """

    def __init__(
        self,
        scope: Construct,
        context: StackContext,
        **kwargs: Any,
    ) -> None:
        _cdk = context.module.profile.cdk
        _name: str = resolve_stack_name(
            context.stackcoord,
            account_id=context.account_id,
            region=context.region,
            template=_cdk.stack_name if _cdk else None,
        )
        # The synthesizer of the legacy apps, so a migrated stack keeps its assets
        kwargs.setdefault("synthesizer", cdk.CliCredentialsStackSynthesizer())
        super().__init__(
            scope,
            _name,
            stack_name=_name,
            env=cdk.Environment(account=context.account_id, region=context.region),
            **kwargs,
        )
        self.context: StackContext = context
        for _key, _value in context.get_tags().items():
            cdk.Tags.of(self).add(_key, _value)

    def upstream(
        self,
        module: str,
    ) -> dict[str, str]:
        """
        Outputs of an upstream CDK module's deployed stack in the same account, read from
        CloudFormation while the app synthesizes, e.g. `self.upstream("storage")["BucketName"]`.

        Raises NotFoundError if the module is not listed in this module's `upstream_modules`,
        CdkError if its stack is not deployed.

        """
        _coord = self.context.upstream_stackcoord(module)
        _cdk = self.context.platform.get_module(module).profile.cdk
        _name: str = resolve_stack_name(
            _coord,
            account_id=self.context.account_id,
            region=self.context.region,
            template=_cdk.stack_name if _cdk else None,
        )
        return fetch_outputs(_name, self.context.region)
