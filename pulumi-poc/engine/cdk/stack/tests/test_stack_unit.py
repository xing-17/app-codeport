from __future__ import annotations

from types import SimpleNamespace
from typing import Any

import aws_cdk as cdk
import pytest
from aws_cdk import aws_s3 as s3
from aws_cdk.assertions import Template

from engine.cdk import CdkError
from engine.cdk.stack import StackFramework, StackProgram
from workspace import StackCoord

COORD = StackCoord(platform="dl", account="prod", module="storage")


def _context(stack_name: str | None = None) -> Any:
    return SimpleNamespace(
        stackcoord=COORD,
        account_id="123456789012",
        region="ap-southeast-2",
        module=SimpleNamespace(
            profile=SimpleNamespace(
                cdk=SimpleNamespace(stack_name=stack_name) if stack_name else None
            )
        ),
        get_tags=lambda: {"owner": "platform", "env": "prod"},
        inject_dotenv=lambda: None,
    )


class _Stack(StackFramework):
    def __init__(self, scope: Any, context: Any) -> None:
        super().__init__(scope, context)
        s3.Bucket(self, "Bucket")


class TestStackFramework:
    def test_stack_name_defaults_to_the_stackname(self):
        _stack = _Stack(cdk.App(), _context())
        assert _stack.stack_name == "dl-prod-storage-stack"

    def test_stack_name_comes_from_the_module(self):
        _stack = _Stack(cdk.App(), _context("legacy-{module}"))
        assert _stack.stack_name == "legacy-storage"

    def test_construct_id_is_the_stack_name(self):
        _app = cdk.App()
        _stack = _Stack(_app, _context("legacy-{module}"))
        assert _app.node.try_find_child("legacy-storage") is _stack

    def test_account_and_region(self):
        _stack = _Stack(cdk.App(), _context())
        assert (_stack.account, _stack.region) == ("123456789012", "ap-southeast-2")

    def test_tags_come_from_the_context(self):
        _template = Template.from_stack(_Stack(cdk.App(), _context()))
        _bucket = next(iter(_template.find_resources("AWS::S3::Bucket").values()))
        _tags = {_t["Key"]: _t["Value"] for _t in _bucket["Properties"]["Tags"]}
        assert _tags == {"owner": "platform", "env": "prod"}

    def test_uses_the_cli_credentials_synthesizer(self):
        _stack = _Stack(cdk.App(), _context())
        assert isinstance(_stack.synthesizer, cdk.CliCredentialsStackSynthesizer)

    def test_upstream_reads_the_outputs_of_the_upstream_stack(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        _ctx = _context()
        _ctx.upstream_stackcoord = COORD.with_module
        _ctx.platform = SimpleNamespace(
            get_module=lambda _m: SimpleNamespace(profile=SimpleNamespace(cdk=None))
        )
        _seen: list[tuple[str, str]] = []

        def _fetch(stack_name: str, region: str) -> dict[str, str]:
            _seen.append((stack_name, region))
            return {"BucketName": "b"}

        monkeypatch.setattr("engine.cdk.stack.framework.fetch_outputs", _fetch)
        _stack = _Stack(cdk.App(), _ctx)
        assert _stack.upstream("network") == {"BucketName": "b"}
        assert _seen == [("dl-prod-network-stack", "ap-southeast-2")]

    def test_synthesizer_can_be_overridden(self):
        class _Own(StackFramework):
            pass

        _synth = cdk.DefaultStackSynthesizer()
        _stack = _Own(cdk.App(), _context(), synthesizer=_synth)
        assert _stack.synthesizer is _synth


class TestStackProgram:
    def test_run_builds_and_synthesizes_the_stack(self):
        _app = StackProgram(_Stack, _context()).run()
        _assembly = _app.synth()
        assert [_s.stack_name for _s in _assembly.stacks] == ["dl-prod-storage-stack"]

    def test_run_injects_the_dotenv(self):
        _calls: list[str] = []
        _ctx = _context()
        _ctx.inject_dotenv = lambda: _calls.append("injected")
        StackProgram(_Stack, _ctx).run()
        assert _calls == ["injected"]

    def test_context_is_read_from_the_environment_when_not_given(
        self, monkeypatch: pytest.MonkeyPatch
    ):
        _ctx = _context()
        _seen: dict[str, str] = {}

        def _from_workspace(**codes: str) -> Any:
            _seen.update(codes)
            return _ctx

        monkeypatch.setattr("engine.cdk.stack.program.StackContext.from_workspace", _from_workspace)
        monkeypatch.setenv("DL_PLATFORM", "dl")
        monkeypatch.setenv("DL_ACCOUNT", "prod")
        monkeypatch.setenv("DL_MODULE", "storage")
        StackProgram(_Stack).run()
        assert _seen == {"platform": "dl", "account": "prod", "module": "storage"}

    @pytest.mark.parametrize("missing", ["DL_PLATFORM", "DL_ACCOUNT", "DL_MODULE"])
    def test_missing_code_raises(self, monkeypatch: pytest.MonkeyPatch, missing: str):
        _env = {"DL_PLATFORM": "dl", "DL_ACCOUNT": "prod", "DL_MODULE": "storage"}
        del _env[missing]
        with pytest.raises(CdkError, match=f"{missing} not set"):
            StackProgram.context_from_env(_env)
