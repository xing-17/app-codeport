from __future__ import annotations

from enum import StrEnum

from ._errors import RunnerError


class StackAction(StrEnum):
    """
    What to do with a stack, in words that belong to no engine.

    Each engine translates an action into its own CLI command, e.g. `deploy` is
    `pulumi up` and `cdk deploy`; `preview` is `pulumi preview` and `cdk diff`.

    Members:
    ----------
    DEPLOY:
        Create or update the stack
    PREVIEW:
        Show what a deploy would change, change nothing
    DIFF:
        Like `PREVIEW`, in detail
    DESTROY:
        Remove everything in the stack
    REFRESH:
        Bring the engine's record of the stack in line with the cloud
    OUTPUTS:
        Print the stack outputs

    Attributes:
    ----------
    scoped (bool):
        Whether it may run on the upstream / downstream stacks as well, property

    """

    DEPLOY = "deploy"
    PREVIEW = "preview"
    DIFF = "diff"
    DESTROY = "destroy"
    REFRESH = "refresh"
    OUTPUTS = "outputs"

    @property
    def scoped(self) -> bool:
        return self is not StackAction.OUTPUTS

    @classmethod
    def parse(
        cls,
        verb: str,
    ) -> StackAction:
        """
        The action named by `verb`.

        Raises:
        ----------
        RunnerError:
            `verb` is not an action

        """
        try:
            return cls(verb)
        except ValueError:
            _names: str = ", ".join(_a.value for _a in cls)
            _msg: str = f"Unknown action '{verb}', use one of: {_names}"
            raise RunnerError(_msg) from None
