from __future__ import annotations

import boto3
from botocore.exceptions import BotoCoreError, ClientError

from ._errors import CdkError


def fetch_outputs(
    stack_name: str,
    region: str,
) -> dict[str, str]:
    """
    The outputs of a deployed CloudFormation stack, by output key.

    Raises:
    ----------
    CdkError:
        The stack does not exist or cannot be read

    """
    try:
        _client = boto3.client("cloudformation", region_name=region)
        _stacks = _client.describe_stacks(StackName=stack_name)["Stacks"]
    except (BotoCoreError, ClientError) as e:
        _msg: str = f"Cannot read the outputs of stack '{stack_name}' in {region}: {e}"
        raise CdkError(_msg) from e
    return {_o["OutputKey"]: _o.get("OutputValue", "") for _o in _stacks[0].get("Outputs", [])}
