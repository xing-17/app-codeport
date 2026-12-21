from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from workspace.profile import ModuleCdk, ModuleProfile, ProfileError


class TestModuleProfile:
    def test_kind(self):
        assert ModuleProfile.kind == "module"

    def test_engine_defaults_to_pulumi(self):
        assert ModuleProfile(code="storage").engine == "pulumi"

    @pytest.mark.parametrize("value", ["pulumi", "cdk"])
    def test_engine_accepts_pulumi_and_cdk(self, value: str):
        assert ModuleProfile(code="storage", engine=value).engine == value  # type: ignore[arg-type]

    @pytest.mark.parametrize("value", ["", "terraform", "Pulumi", "CDK"])
    def test_engine_rejects_anything_else(self, value: str):
        with pytest.raises(ValidationError):
            ModuleProfile(code="storage", engine=value)  # type: ignore[arg-type]

    def test_upstream_modules_defaults_to_empty(self):
        assert ModuleProfile(code="storage").upstream_modules == ()

    def test_upstream_modules_accepts_list(self):
        _obj = ModuleProfile(code="app", upstream_modules=["network", "storage"])
        assert _obj.upstream_modules == ("network", "storage")

    def test_upstream_modules_order_is_kept(self):
        _obj = ModuleProfile(code="app", upstream_modules=["b", "a"])
        assert _obj.upstream_modules == ("b", "a")

    def test_duplicates_raise(self):
        with pytest.raises(ValidationError, match="duplicates: a"):
            ModuleProfile(code="app", upstream_modules=["a", "b", "a"])

    def test_self_dependency_raises(self):
        with pytest.raises(ValidationError, match="cannot depend on itself"):
            ModuleProfile(code="app", upstream_modules=["app"])

    def test_upstream_modules_is_immutable(self):
        _obj = ModuleProfile(code="app", upstream_modules=["a"])
        with pytest.raises(AttributeError):
            _obj.upstream_modules.append("b")  # type: ignore[attr-defined]


class TestModuleCdk:
    def test_cdk_defaults_to_none(self):
        assert ModuleProfile(code="storage").cdk is None

    def test_stack_name_defaults_to_none(self):
        assert ModuleCdk().stack_name is None

    def test_cdk_settings_with_the_cdk_engine(self):
        _obj = ModuleProfile(code="app", engine="cdk", cdk={"stack_name": "{module}-app-stack"})  # type: ignore[arg-type]
        assert _obj.cdk == ModuleCdk(stack_name="{module}-app-stack")

    @pytest.mark.parametrize("engine", ["pulumi", None])
    def test_cdk_settings_need_the_cdk_engine(self, engine: str | None):
        _fields = {"engine": engine} if engine else {}
        with pytest.raises(ValidationError, match="has cdk settings but its engine is 'pulumi'"):
            ModuleProfile(code="app", cdk={"stack_name": "x"}, **_fields)  # type: ignore[arg-type]

    def test_empty_stack_name_raises(self):
        with pytest.raises(ValidationError):
            ModuleCdk(stack_name="")

    def test_unknown_key_raises(self):
        with pytest.raises(ValidationError):
            ModuleCdk(nope=1)  # type: ignore[call-arg]


class TestModuleProfileYaml:
    def test_from_yaml(self, tmp_path: Path):
        _target = tmp_path / "module.yml"
        _target.write_text(
            "module:\n  code: app\n  upstream_modules:\n    - network\n    - storage\n",
            encoding="utf-8",
        )
        _obj = ModuleProfile.from_yaml(_target)
        assert _obj.upstream_modules == ("network", "storage")

    def test_from_yaml_duplicates_raise_profile_error(self, tmp_path: Path):
        _target = tmp_path / "module.yml"
        _target.write_text(
            "module:\n  code: app\n  upstream_modules: [a, a]\n",
            encoding="utf-8",
        )
        with pytest.raises(ProfileError, match="Invalid module"):
            ModuleProfile.from_yaml(_target)

    def test_from_yaml_self_dependency_raises_profile_error(self, tmp_path: Path):
        _target = tmp_path / "module.yml"
        _target.write_text(
            "module:\n  code: app\n  upstream_modules: [app]\n",
            encoding="utf-8",
        )
        with pytest.raises(ProfileError, match="Invalid module"):
            ModuleProfile.from_yaml(_target)

    def test_to_mapping_dumps_list(self):
        _obj = ModuleProfile(code="app", upstream_modules=["a"])
        assert _obj.to_mapping()["upstream_modules"] == ["a"]
