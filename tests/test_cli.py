import httpx
import pytest

from peerlink.cli import discover_bridge_agents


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
