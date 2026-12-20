from __future__ import annotations

import subprocess
import sys

import pytest

import workspace


def test_all_has_no_duplicates():
    assert len(workspace.__all__) == len(set(workspace.__all__))


@pytest.mark.parametrize("name", workspace.__all__)
def test_every_exported_name_resolves(name: str):
    assert getattr(workspace, name) is not None


def test_workspace_does_not_import_an_engine():
    _code: str = (
        "import sys, workspace; sys.exit(any(m.split('.')[0] == 'engine' for m in sys.modules))"
    )
    assert subprocess.run([sys.executable, "-c", _code], check=False).returncode == 0  # noqa: S603
