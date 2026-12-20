from __future__ import annotations

import pytest
from omegaconf.errors import ReadonlyConfigError

from engine import StackContext
from workspace import (
    DependencyCycleError,
    ModulesGraph,
    NotFoundError,
    ProfileError,
    StackCoord,
    Workspace,
)

from ._harness import AppTree


@pytest.fixture
def dl(app: AppTree) -> AppTree:
    # network <- storage <- service, two accounts, so six stacks
    app.add_platform(
        "dl",
        env={"LAYER": "platform", "ONLY_PLATFORM": "p"},
        resources={"bucket": {"data": {"name": "dl-data", "class": "standard"}}},
        tags={"team": "platform", "env": "shared"},
    )
    app.add_account(
        "dl",
        "prod",
        account="111111111111",
        env={"LAYER": "account"},
        resources={"bucket": {"data": {"name": "dl-prod-data"}}},
        tags={"env": "prod"},
    )
    app.add_account("dl", "dev", account="222222222222", region="us-east-1")
    app.add_module("dl", "network")
    app.add_module(
        "dl",
        "storage",
        upstream=("network",),
        env={"LAYER": "module"},
        resources={"bucket": {"data": {"class": "ia"}}},
        tags={"owner": "storage"},
    )
    app.add_module("dl", "service", upstream=("storage",))
    return app


class TestDiscovery:
    def test_finds_every_stack(self, dl: AppTree):
        _workspace = Workspace.load()
        assert _workspace.platform_codes == ["dl"]
        assert sorted(_workspace.stacknames) == sorted(
            f"dl-{_a}-{_m}-stack"
            for _a in ("prod", "dev")
            for _m in ("network", "storage", "service")
        )

    def test_nodes_come_from_the_files(self, dl: AppTree):
        _platform = Workspace.load().get_platform("dl")
        assert sorted(_platform.account_codes) == ["dev", "prod"]
        assert _platform.get_account("dev").profile.region == "us-east-1"
        assert _platform.get_account("prod").profile.account == "111111111111"
        assert sorted(_platform.module_codes) == ["network", "service", "storage"]

    def test_skips_underscore_and_hidden_directories(self, dl: AppTree):
        dl.add_module("dl", "_draft")
        dl.add_account("dl", ".cache")
        assert sorted(Workspace.load().get_platform("dl").module_codes) == [
            "network",
            "service",
            "storage",
        ]

    def test_load_is_cached_and_sees_the_tree_at_first_call(self, dl: AppTree):
        _first = Workspace.load()
        dl.add_module("dl", "late")
        assert Workspace.load() is _first
        assert "late" not in _first.get_platform("dl").module_codes
        assert "late" in Workspace().get_platform("dl").module_codes


class TestDependencyOrder:
    def test_deploy_and_destroy_order(self, dl: AppTree):
        _graph = ModulesGraph(Workspace.load().get_platform("dl").modules)
        assert [_m.code for _m in _graph.order(["service"])] == ["network", "storage", "service"]
        assert [_m.code for _m in _graph.order(["network"], reverse=True)] == [
            "service",
            "storage",
            "network",
        ]

    def test_upstream_of_a_stack_is_a_stack_of_the_same_account(self, dl: AppTree):
        _workspace = Workspace.load()
        _context = StackContext.from_workspace("dl", "prod", "storage", _workspace)
        _coord = _context.upstream_stackcoord("network")
        assert _coord == StackCoord(platform="dl", account="prod", module="network")
        assert _coord.stackname in _workspace.stacknames

    def test_unknown_upstream_fails_the_whole_platform(self, dl: AppTree):
        dl.add_module("dl", "orphan", upstream=("ghost",))
        with pytest.raises(NotFoundError, match="orphan.*ghost"):
            Workspace.load()

    def test_cycle_fails_the_whole_platform(self, dl: AppTree):
        dl.add_module("dl", "network", upstream=("service",))
        with pytest.raises(DependencyCycleError):
            Workspace.load()


class TestStackContextLayers:
    def test_resources_are_merged_platform_account_module(self, dl: AppTree):
        _context = StackContext.from_workspace("dl", "prod", "storage")
        assert _context.get_resources(["bucket", "data"]) == {
            "name": "dl-prod-data",
            "class": "ia",
        }

    def test_account_without_override_keeps_the_platform_value(self, dl: AppTree):
        _context = StackContext.from_workspace("dl", "dev", "storage")
        assert _context.get_resources(["bucket", "data", "name"]) == "dl-data"

    def test_tags(self, dl: AppTree):
        _context = StackContext.from_workspace("dl", "prod", "storage")
        assert _context.get_tags() == {"team": "platform", "env": "prod", "owner": "storage"}

    def test_dotenv_later_layer_wins(self, dl: AppTree):
        _context = StackContext.from_workspace("dl", "prod", "storage")
        assert _context.dotenv == {"LAYER": "module", "ONLY_PLATFORM": "p"}
        assert StackContext.from_workspace("dl", "prod", "network").dotenv["LAYER"] == "account"

    def test_account_and_region_come_from_the_account_file(self, dl: AppTree):
        _context = StackContext.from_workspace("dl", "dev", "network")
        assert (_context.account_id, _context.region) == ("222222222222", "us-east-1")

    def test_resources_are_read_only(self, dl: AppTree):
        _context = StackContext.from_workspace("dl", "prod", "storage")
        with pytest.raises(ReadonlyConfigError):
            _context.resources.bucket.data.name = "x"

    def test_template_in_a_yml_file_is_rendered_from_its_own_keys(self, dl: AppTree):
        (dl.platform_dir("dl") / "accounts" / "prod" / "account.yml").write_text(
            "account:\n"
            "  code: prod\n"
            "  name: production\n"
            "  account: '111111111111'\n"
            "  region: ap-southeast-2\n"
            "  resources:\n"
            "    bucket:\n"
            "      data:\n"
            '        name: "{{ account.name }}-data"\n',
            encoding="utf-8",
        )
        _context = StackContext.from_workspace("dl", "prod", "network")
        assert _context.get_resources(["bucket", "data", "name"]) == "production-data"

    def test_from_stack_finds_the_coordinate_from_pulumi_names(self, dl: AppTree):
        _context = StackContext.from_stack(stack="dl-dev-service-stack", project="service")
        assert _context.stackcoord == StackCoord(platform="dl", account="dev", module="service")

    def test_from_stack_rejects_a_foreign_project(self, dl: AppTree):
        with pytest.raises(NotFoundError, match="project 'service'"):
            StackContext.from_stack(stack="dl-dev-service-stack", project="storage")

    def test_unknown_resource_path(self, dl: AppTree):
        _context = StackContext.from_workspace("dl", "prod", "storage")
        with pytest.raises(NotFoundError, match=r"bucket\.logs"):
            _context.get_resources(["bucket", "logs"])


class TestBrokenFiles:
    def test_invalid_module_profile_stops_the_load(self, dl: AppTree):
        (dl.platform_dir("dl") / "modules" / "network" / "module.yml").write_text(
            "module:\n  code: network\n  surprise: 1\n", encoding="utf-8"
        )
        with pytest.raises(ProfileError, match="module.yml"):
            Workspace.load()

    def test_missing_account_id_stops_the_load(self, dl: AppTree):
        (dl.platform_dir("dl") / "accounts" / "dev" / "account.yml").write_text(
            "account:\n  code: dev\n  region: us-east-1\n", encoding="utf-8"
        )
        with pytest.raises(ProfileError, match="account.yml"):
            Workspace.load()
