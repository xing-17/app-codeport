from __future__ import annotations

import importlib.util
from pathlib import Path


def pytest_ignore_collect(collection_path: Path) -> bool | None:
    if not collection_path.is_dir():
        return None

    # A module with an environment.yml is tested in that environment, not in this one
    if collection_path.parent.name == "modules" and (collection_path / "environment.yml").is_file():
        return True

    # The CDK stack code needs aws-cdk-lib, which only the CDK modules' environments have
    if (
        collection_path.parts[-3:] == ("engine", "cdk", "stack")
        and importlib.util.find_spec("aws_cdk") is None
    ):
        return True
    return None
