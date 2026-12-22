"""Pruebas de la demo pública por HTTP, con la API simulada."""

import httpx
import pytest
import respx
from mcp import Client

from datos_colombia_mcp.server import create_http_app, mcp
from datos_colombia_mcp.socrata import BASE_URL

pytestmark = pytest.mark.anyio
RESOURCE = "/resource/32sa-8pi3.json"
HOST = "demo.example.com"
TRM_ROW = {
    "valor": "3445.69",
    "vigenciadesde": "2026-12-19T00:00:00.000",
    "vigenciahasta": "2026-12-21T00:00:00.000",
}


@pytest.fixture
def api():
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as mock:
        mock.get(RESOURCE).respond(json=[TRM_ROW])
        mock.get("/api/catalog/v1").respond(json={"results": []})
        yield mock


@pytest.fixture
async def http(api, monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", HOST)
    app = create_http_app()
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url=f"https://{HOST}") as client,
    ):
        yield client


async def call(http, name="get_trm", ip="203.0.113.7", arguments=None, headers=None):
    response = await http.post(
        "/mcp",
        headers={
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-06-18",
            "CF-Connecting-IP": ip,
            **(headers or {}),
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments or {}},
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["result"]


async def test_health(http):
    response = await http.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


async def test_unknown_host_is_rejected(http):
    response = await http.post("/mcp", headers={"Host": "evil.example"}, json={})
    assert response.status_code == 421


async def test_fourth_query_is_rejected(http):
    remaining = [
        (await call(http))["structuredContent"]["remaining_queries"] for _ in range(3)
    ]
    assert remaining == [2, 1, 0]
    rejected = await call(http, headers={"X-Forwarded-For": "198.51.100.1"})
    assert rejected["isError"]
    assert "github.com" in rejected["content"][0]["text"]
    assert not (await call(http, ip="203.0.113.8")).get("isError")


async def test_search_does_not_use_quota(http):
    for _ in range(4):
        result = await call(http, "search_datasets", arguments={"text": "aire"})
        assert not result.get("isError")
    assert (await call(http))["structuredContent"]["remaining_queries"] == 2


async def test_failed_query_does_not_use_quota(http, api):
    api.get(RESOURCE).respond(400, json={"message": "No such column: x"})
    arguments = {"dataset_id": "32sa-8pi3", "where": "x=1"}
    assert (await call(http, "query_dataset", arguments=arguments))["isError"]
    api.get(RESOURCE).respond(json=[TRM_ROW])
    assert (await call(http))["structuredContent"]["remaining_queries"] == 2


async def test_local_use_has_no_limit(api):
    async with Client(mcp) as client:
        for _ in range(5):
            result = await client.call_tool("get_trm", {})
            assert not result.is_error
            assert "remaining_queries" not in result.structured_content
