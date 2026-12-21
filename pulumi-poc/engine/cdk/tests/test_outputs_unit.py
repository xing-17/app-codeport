from __future__ import annotations

from typing import Any

import pytest
from botocore.exceptions import ClientError

from engine.cdk import CdkError
from engine.cdk import outputs as outputs_module


class _Client:
    def __init__(self, stacks: list[dict[str, Any]] | Exception) -> None:
        self._stacks = stacks
        self.asked: list[str] = []

    def describe_stacks(self, StackName: str) -> dict[str, Any]:  # noqa: N803
        self.asked.append(StackName)
        if isinstance(self._stacks, Exception):
            raise self._stacks
        return {"Stacks": self._stacks}


def _patch(monkeypatch: pytest.MonkeyPatch, client: _Client) -> None:
    monkeypatch.setattr(outputs_module.boto3, "client", lambda *_, **__: client)


class TestFetchOutputs:
    def test_outputs_by_key(self, monkeypatch: pytest.MonkeyPatch):
        _client = _Client(
            [{"Outputs": [{"OutputKey": "A", "OutputValue": "1"}, {"OutputKey": "B"}]}]
        )
        _patch(monkeypatch, _client)
        assert outputs_module.fetch_outputs("s", "ap-southeast-2") == {"A": "1", "B": ""}
        assert _client.asked == ["s"]

    def test_stack_without_outputs(self, monkeypatch: pytest.MonkeyPatch):
        _patch(monkeypatch, _Client([{}]))
        assert outputs_module.fetch_outputs("s", "ap-southeast-2") == {}

    def test_missing_stack_raises(self, monkeypatch: pytest.MonkeyPatch):
        _error = ClientError(
            {"Error": {"Code": "ValidationError", "Message": "does not exist"}}, "DescribeStacks"
        )
        _patch(monkeypatch, _Client(_error))
        with pytest.raises(CdkError, match="Cannot read the outputs of stack 's'"):
            outputs_module.fetch_outputs("s", "ap-southeast-2")
