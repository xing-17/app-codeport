"""Standalone entry point. All deployment settings come from constants.py."""

import re

import aws_cdk as cdk

import constants
from backend.component import Backend


def main() -> None:
    if not re.fullmatch(r"\d{12}", constants.DEV_ACCOUNT):
        raise ValueError("Set DEV_ACCOUNT in constants.py to the real 12-digit account ID.")
    if not constants.DEV_REGION:
        raise ValueError("Set DEV_REGION in constants.py.")
    for name in ("ENABLE_SCAN_TAGS", "ENABLE_AUTO_DELETE"):
        if not isinstance(getattr(constants, name), bool):
            raise ValueError(f"{name} in constants.py must be True or False.")

    app = cdk.App()
    Backend(
        app,
        constants.STACK_NAME,
        env=cdk.Environment(account=constants.DEV_ACCOUNT, region=constants.DEV_REGION),
    )
    app.synth()


if __name__ == "__main__":
    main()
