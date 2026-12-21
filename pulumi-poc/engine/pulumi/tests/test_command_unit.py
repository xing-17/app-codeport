from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from engine._test._fakes import FakeWorkspace
from engine.pulumi import PulumiCommand, PulumiError
from engine.pulumi import command as command_module
from engine.runner import RunnerError, StackAction
from workspace import NotFoundError, StackCoord

BACKEND_URL = "s3://datalake-prod-pulumi-states?region=ap-southeast-2&awssdk=v2"


@pytest.fixture
def command() -> PulumiCommand:
    return PulumiCommand("dl", "prod", "storage", workspace=FakeWorkspace())  # type: ignore[arg-type]


class TestResolve:
    def test_coord(self, command: PulumiCommand):
        assert command.coord == StackCoord(platform="dl", account="prod", module="storage")

    def test_cwd_is_the_module_dir(self, command: PulumiCommand):
        assert command.cwd == Path("/app/modules/storage")

    def test_backend_url_comes_from_the_account(self, command: PulumiCommand):
        assert command.backend_url == BACKEND_URL

    @pytest.mark.parametrize(
        ("codes", "message"),
        [
            (("x", "prod", "storage"), "Platform"),
            (("dl", "x", "storage"), "Account"),
            (("dl", "prod", "x"), "Module"),
        ],
    )
    def test_unknown_code_raises(self, codes: tuple[str, str, str], message: str):
        with pytest.raises(NotFoundError, match=message):
            PulumiCommand(*codes, workspace=FakeWorkspace())  # type: ignore[arg-type]


class TestEnv:
    def test_backend_overrides_the_inherited_one(
        self, command: PulumiCommand, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("PULUMI_BACKEND_URL", "file://~")
        assert command.env["PULUMI_BACKEND_URL"] == BACKEND_URL

    def test_passphrase_defaults_to_empty(
        self, command: PulumiCommand, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.delenv("PULUMI_CONFIG_PASSPHRASE", raising=False)
        assert command.env["PULUMI_CONFIG_PASSPHRASE"] == ""

    def test_passphrase_keeps_the_inherited_one(
        self, command: PulumiCommand, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setenv("PULUMI_CONFIG_PASSPHRASE", "inherited")
        assert command.env["PULUMI_CONFIG_PASSPHRASE"] == "inherited"  # noqa: S105


class TestArgv:
    def test_targets_the_stack_of_the_module(self, command: PulumiCommand):
        assert command.argv(["outputs"]) == [
            "pulumi",
            "--cwd",
            "/app/modules/storage",
            "--stack",
            "dl-prod-storage-stack",
            "stack",
            "output",
        ]

    @pytest.mark.parametrize(
        ("action", "words"),
        [
            ("deploy", ["up"]),
            ("preview", ["preview"]),
            ("diff", ["preview", "--diff"]),
            ("destroy", ["destroy"]),
            ("refresh", ["refresh"]),
            ("outputs", ["stack", "output"]),
        ],
    )
    def test_action_becomes_a_pulumi_command(
        self, command: PulumiCommand, action: str, words: list[str]
    ):
        assert command.argv([action])[5:] == words

    def test_options_are_passed_on(self, command: PulumiCommand):
        assert command.argv(["deploy", "--yes"])[5:] == ["up", "--yes"]

    @pytest.mark.parametrize("args", [[], ["up"], ["stack", "output"]])
    def test_pulumi_words_are_not_actions(self, command: PulumiCommand, args: list[str]):
        with pytest.raises(RunnerError, match="Unknown action"):
            command.argv(args)

    def test_offers_every_action(self):
        assert PulumiCommand.actions == frozenset(StackAction)


class TestRun:
    def test_returns_the_exit_code(self, command: PulumiCommand, monkeypatch: pytest.MonkeyPatch):
        _calls: list[Any] = []

        def _run(argv: list[str], **kwargs: Any) -> Any:
            _calls.append((argv, kwargs))
            return SimpleNamespace(returncode=3)

        monkeypatch.setattr(command_module.shutil, "which", lambda _: "/bin/pulumi")
        monkeypatch.setattr(command_module.subprocess, "run", _run)
        assert command.run(["deploy"]) == 3
        assert _calls[0][0] == command.argv(["deploy"])
        assert _calls[0][1]["env"]["PULUMI_BACKEND_URL"] == BACKEND_URL

    def test_missing_executable_raises(
        self, command: PulumiCommand, monkeypatch: pytest.MonkeyPatch
    ):
        monkeypatch.setattr(command_module.shutil, "which", lambda _: None)
        with pytest.raises(PulumiError):
            command.run(["deploy"])
