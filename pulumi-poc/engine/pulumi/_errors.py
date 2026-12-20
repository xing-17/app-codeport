from __future__ import annotations

from engine.runner._errors import RunnerError


class PulumiError(RunnerError):
    """The Pulumi CLI cannot be run."""
