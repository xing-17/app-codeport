"""
Engines of the cloud platform on AWS: Pulumi and CDK, side by side.

Every public class of the subpackages is re-exported here, e.g.
`from engine import StackFramework`; the subpackage path works as well.
Whatever does not depend on an engine (workspace, settings, packages, helpers)
lives in the top-level `workspace` package.

Subpackages:
----------
    cdk:
        the AWS CDK engine, a placeholder that resolves a stack and runs nothing yet
    pulumi:
        the Pulumi engine: the CLI aimed at one stack, the account bootstrap
        (state bucket, parent role) and the stack framework
    runner:
        runs a command on a module's stack, and on the stacks around it, with the module's engine

"""

from __future__ import annotations

from .cdk import (
    CdkCommand,
    CdkError,
)
from .pulumi import (
    Bootstrap,
    BootstrapContext,
    BootstrapError,
    BootstrapResult,
    PulumiCommand,
    PulumiError,
    StackComponent,
    StackContext,
    StackError,
    StackFramework,
    StackOutputError,
    StackOutputs,
    StackProgram,
    StackUpstream,
)
from .runner import (
    RunnerError,
    StackPlan,
    StackRunner,
    runner_for,
)

__all__ = [
    "Bootstrap",
    "BootstrapContext",
    "BootstrapError",
    "BootstrapResult",
    "CdkCommand",
    "CdkError",
    "PulumiCommand",
    "PulumiError",
    "RunnerError",
    "StackComponent",
    "StackContext",
    "StackError",
    "StackFramework",
    "StackOutputError",
    "StackOutputs",
    "StackPlan",
    "StackProgram",
    "StackRunner",
    "StackUpstream",
    "runner_for",
]
