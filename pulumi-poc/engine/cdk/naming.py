from __future__ import annotations

import re

from workspace import StackCoord

from ._errors import CdkError

_VALID = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,127}$")


def resolve_stack_name(
    coord: StackCoord,
    *,
    account_id: str,
    region: str,
    template: str | None = None,
) -> str:
    """
    The CloudFormation stack name of a stack.

    Args:
    ----------
    coord (StackCoord):
        The stack
    account_id (str), region (str):
        The account of the stack
    template (str | None):
        `cdk.stack_name` of the module; may use `{platform}`, `{account}`,
        `{module}`, `{account_id}` and `{region}`. Default is `coord.stackname`

    Raises:
    ----------
    CdkError:
        The template uses another placeholder, or the result is not a valid
        CloudFormation stack name

    """
    if template is None:
        return coord.stackname

    try:
        _name: str = template.format(
            platform=coord.platform,
            account=coord.account,
            module=coord.module,
            account_id=account_id,
            region=region,
        )
    except (KeyError, IndexError, ValueError) as e:
        _msg: str = f"Invalid stack_name '{template}' of module '{coord.module}': {e!r}"
        raise CdkError(_msg) from e

    if not _VALID.fullmatch(_name):
        _msg: str = (
            f"Stack name '{_name}' of module '{coord.module}' is not valid: "
            "letters, digits and '-', starting with a letter, at most 128 characters"
        )
        raise CdkError(_msg)
    return _name
