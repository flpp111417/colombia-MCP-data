"""Pruebas del servidor con el cliente en memoria del SDK y la API simulada."""

import pytest
import respx
from mcp import Client

from datos_colombia_mcp.models.socrata import BASE_URL
from datos_colombia_mcp.server import mcp

pytestmark = pytest.mark.anyio
RESOURCE = "/resource/32sa-8pi3.json"


@pytest.fixture
def api():
    with respx.mock(base_url=BASE_URL, assert_all_called=False) as mock:
        yield mock


async def call(name, **arguments):
    async with Client(mcp) as c:
        return await c.call_tool(name, arguments)


def text(result):
    return result.content[0].text


async def test_tools_are_listed_and_read_only():
    async with Client(mcp) as c:
        tools = {h.name: h for h in (await c.list_tools()).tools}
    assert set(tools) == {
        "search_datasets",
        "describe_dataset",
        "query_dataset",
        "get_trm",
    }
    for h in tools.values():
        assert h.description and h.annotations.read_only_hint
        assert "ctx" not in h.input_schema["properties"]


async def test_search(api):
    resource = {"id": "58ct-h586", "name": "Calidad de Aire"}
    api.get("/api/catalog/v1").respond(json={"results": [{"resource": resource}]})
    r = await call("search_datasets", text="aire")
    assert not r.is_error
    assert r.structured_content["results"][0]["id"] == "58ct-h586"


async def test_describe(api):
    api.get("/api/views/32sa-8pi3.json").respond(json={"name": "TRM", "columns": []})
    r = await call("describe_dataset", dataset_id="32sa-8pi3")
    assert r.structured_content["name"] == "TRM"


@pytest.mark.parametrize(("limit", "may_have_more"), [(2, True), (3, False)])
async def test_query_warns_when_truncated(api, limit, may_have_more):
    route = api.get(RESOURCE).respond(json=[{"a": "1"}, {"a": "2"}])
    r = await call(
        "query_dataset",
        dataset_id="32sa-8pi3",
        select="a",
        where="a > 0",
        order="a",
        group="a",
        limit=limit,
    )
    assert r.structured_content["row_count"] == 2
    assert r.structured_content["may_have_more"] is may_have_more
    assert dict(route.calls.last.request.url.params) == {
        "$limit": str(limit),
        "$select": "a",
        "$where": "a > 0",
        "$order": "a",
        "$group": "a",
    }


@pytest.mark.parametrize(
    ("arguments", "expected"),
    [
        ({"select": "anio, COUNT( * ) AS n", "group": "anio"}, ["sum(cantidad)"]),
        ({"select": "sum(cantidad)"}, []),
        ({"limit": 1}, ["sin orden"]),
        ({"limit": 1, "order": "anio DESC"}, []),
    ],
)
async def test_query_warns_about_misleading_results(api, arguments, expected):
    columns = [
        {"fieldName": "anio", "dataTypeName": "number"},
        {"fieldName": "cantidad", "dataTypeName": "number"},
    ]
    api.get(RESOURCE).respond(json=[{"n": "1"}])
    api.get("/api/views/32sa-8pi3.json").respond(json={"columns": columns})
    r = await call("query_dataset", dataset_id="32sa-8pi3", **arguments)
    warnings = r.structured_content["warnings"]
    assert len(warnings) == len(expected)
    assert all(e in w for e, w in zip(expected, warnings, strict=True))


async def test_query_survives_a_failed_warning_check(api):
    api.get(RESOURCE).respond(json=[{"n": "1"}])
    api.get("/api/views/32sa-8pi3.json").respond(404)
    r = await call("query_dataset", dataset_id="32sa-8pi3", select="count(*) AS n")
    assert not r.is_error and r.structured_content["warnings"] == []


async def test_trm_parses_date(api):
    row = {
        "valor": "3445.69",
        "vigenciadesde": "2026-12-19T00:00:00.000",
        "vigenciahasta": "2026-12-21T00:00:00.000",
    }
    route = api.get(RESOURCE).respond(json=[row])
    r = await call("get_trm", on_date="2026-12-20")
    assert r.structured_content["value"] == 3445.69
    assert "2026-12-20" in route.calls.last.request.url.params["$where"]


async def test_socrata_error_keeps_detail(api):
    api.get(RESOURCE).respond(400, json={"message": "No such column: x"})
    r = await call("query_dataset", dataset_id="32sa-8pi3", where="x=1")
    assert r.is_error
    assert "No such column: x" in text(r)


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("describe_dataset", {"dataset_id": "../../x"}),
        ("query_dataset", {"dataset_id": "32sa-8pi3", "limit": 101}),
        ("get_trm", {"on_date": "ayer"}),
        ("search_datasets", {"text": ""}),
    ],
)
async def test_invalid_arguments_never_reach_network(api, name, arguments):
    r = await call(name, **arguments)
    assert r.is_error
    assert not api.calls


async def test_prompt():
    async with Client(mcp) as c:
        r = await c.get_prompt("explore_topic", {"topic": "calidad del aire"})
    assert "calidad del aire" in r.messages[0].content.text
