from __future__ import annotations

from engine.runner._errors import RunnerError


class CdkError(RunnerError):
    """The CDK engine cannot run a stack."""
