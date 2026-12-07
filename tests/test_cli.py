import sys

import httpx
import pytest

from peerlink.bridge.registry import (add_agent, load_agents, rebind_agent, registry_path,
                                      validate_workspace)
from peerlink.cli import discover_bridge_agents, main
from peerlink.connector import save_json


class StubClient:
    def __init__(self, status):
        self.status = status

    def call(self, method, path, **kwargs):
        assert (method, path, kwargs) == (
            "GET", "/api/bridge/agents", {"params": {"owner": "alice.dev"}},
        )
        if self.status == 200:
            return [{"id": "demo-project", "owner": "alice.dev"}]
        response = httpx.Response(self.status, request=httpx.Request("GET", "https://hub/api/bridge/agents"))
        response.raise_for_status()


def test_bridge_discovery_works_on_new_hub():
    assert discover_bridge_agents(StubClient(200), "alice.dev")[0]["id"] == "demo-project"


def test_bridge_discovery_falls_back_only_for_old_hub():
    assert discover_bridge_agents(StubClient(404), "alice.dev") == []
    with pytest.raises(httpx.HTTPStatusError):
        discover_bridge_agents(StubClient(403), "alice.dev")


def test_rebind_updates_only_local_workspace_and_preserves_policy(tmp_path, monkeypatch, capsys):
    state = tmp_path / "state"
    wrong = tmp_path / "wrong"
    correct = tmp_path / "correct"
    wrong.mkdir()
    correct.mkdir()
    add_agent(state, "demo-project", wrong, visibility="allowlist",
              allowlist=["alice.dev"], description="Echo test")
    monkeypatch.setattr("peerlink.cli.configured", lambda state: pytest.fail("rebind must stay local"))
    monkeypatch.setattr(sys, "argv", ["peerlink", "--state", str(state),
                                    "agent", "rebind", "demo-project", str(correct)])

    main()

    agent = load_agents(state)["demo-project"]
    assert agent == {"id": "demo-project", "workspace": str(correct), "backend": "echo",
                     "description": "Echo test", "visibility": "allowlist",
                     "allowlist": ["alice.dev"]}
    assert str(wrong) in capsys.readouterr().out


def test_rebind_rejects_unknown_agent_and_broad_or_missing_paths(tmp_path, monkeypatch):
    state = tmp_path / "state"
    home = tmp_path / "Users" / "member"
    home.mkdir(parents=True)
    project = home / "project"
    project.mkdir()
    monkeypatch.setattr("peerlink.bridge.registry.Path.home", lambda: home)

    with pytest.raises(ValueError, match="未注册"):
        rebind_agent(state, "missing", project)
    with pytest.raises(ValueError, match="用户目录集合"):
        validate_workspace(home.parent)
    with pytest.raises(FileNotFoundError):
        validate_workspace(home / "not-found")

    save_json(registry_path(state), {"demo-project": {
        "id": "demo-project", "workspace": str(home.parent), "backend": "echo",
        "description": "", "visibility": "allowlist", "allowlist": ["alice.dev"],
    }})
    old, new = rebind_agent(state, "demo-project", project)
    assert (old, new) == (str(home.parent), str(project))
    assert load_agents(state)["demo-project"]["allowlist"] == ["alice.dev"]


@pytest.mark.parametrize("configured_hub, expected_hub", [
    (None, "http://127.0.0.1:8000"),
    ("https://team.example.org", "https://team.example.org"),
])
def test_unpaired_update_check_uses_configured_or_local_hub(tmp_path, monkeypatch,
                                                           configured_hub, expected_hub):
    monkeypatch.delenv("PEERLINK_HUB", raising=False)
    if configured_hub:
        monkeypatch.setenv("PEERLINK_HUB", configured_hub)
    checked = []
    monkeypatch.setattr("peerlink.cli.check_releases", checked.append)
    monkeypatch.setattr(sys, "argv", ["peerlink", "--state", str(tmp_path), "update-check"])
    main()
    assert checked == [expected_hub]
