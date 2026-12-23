from datetime import date

import httpx
import pytest
import respx

from datos_colombia_mcp.models.socrata import BASE_URL, SocrataClient, SocrataError

pytestmark = pytest.mark.anyio
RESOURCE = "/resource/32sa-8pi3.json"
TRM_ROW = {
    "valor": "3445.69",
    "unidad": "COP",
    "vigenciadesde": "2026-12-19T00:00:00.000",
    "vigenciahasta": "2026-12-21T00:00:00.000",
}


@pytest.fixture
async def client():
    async with SocrataClient(retry_delay=0) as c:
        yield c


@pytest.fixture
def api():
    with respx.mock(base_url=BASE_URL) as mock:
        yield mock


async def test_search_summarizes_results(client, api):
    resource = {
        "id": "58ct-h586",
        "name": "Calidad de Aire",
        "attribution": "AMB",
        "description": "x" * 500,
        "data_updated_at": "2020-09-29T14:34:29.000Z",
    }
    route = api.get("/api/catalog/v1").respond(json={"results": [{"resource": resource}]})
    [r] = await client.search("aire", 1)
    assert (r["id"], r["data_updated_at"]) == ("58ct-h586", "2020-09-29")
    assert len(r["description"]) == 300
    assert route.calls.last.request.url.params["domains"] == "www.datos.gov.co"


async def test_describe(client, api):
    api.get("/api/views/32sa-8pi3.json").respond(
        json={
            "name": "TRM",
            "rowsUpdatedAt": 0,
            "columns": [{"fieldName": "valor", "name": "VALOR", "dataTypeName": "number"}],
        }
    )
    d = await client.describe("32sa-8pi3")
    assert d["data_updated_at"] == "1970-01-01"
    assert d["columns"] == [{"field": "valor", "name": "VALOR", "type": "number"}]
    assert d["license"] is None


async def test_query_sends_only_used_clauses(client, api):
    route = api.get(RESOURCE).respond(json=[])
    await client.query("32sa-8pi3", where="valor > 4000", limit=5)
    assert dict(route.calls.last.request.url.params) == {
        "$limit": "5",
        "$where": "valor > 4000",
    }


async def test_trm_on_sunday_searches_by_range(client, api):
    route = api.get(RESOURCE).respond(json=[TRM_ROW])
    t = await client.trm(date(2026, 12, 20))
    assert (t["value"], t["valid_to"]) == (3445.69, "2026-12-21")
    assert route.calls.last.request.url.params["$where"] == (
        "vigenciadesde <= '2026-12-20T00:00:00' AND vigenciahasta >= '2026-12-20T00:00:00'"
    )


async def test_trm_without_data(client, api):
    api.get(RESOURCE).respond(json=[])
    with pytest.raises(SocrataError, match="1900-01-01"):
        await client.trm(date(1900, 1, 1))


@pytest.mark.parametrize("bad_id", ["", "abc", "../../x", "32SA-8PI3", "32sa-8pi3\n"])
async def test_invalid_id_never_reaches_network(client, api, bad_id):
    with pytest.raises(SocrataError, match="inválido"):
        await client.query(bad_id)


@pytest.mark.parametrize("limit", [0, -1, 101])
async def test_limit_out_of_range(client, api, limit):
    with pytest.raises(SocrataError, match="entre 1 y 100"):
        await client.query("32sa-8pi3", limit=limit)


async def test_query_error_keeps_detail_and_does_not_retry(client, api):
    route = api.get(RESOURCE).respond(400, json={"message": "No such column: x"})
    with pytest.raises(SocrataError, match="No such column: x"):
        await client.query("32sa-8pi3", where="x=1")
    assert route.call_count == 1


@pytest.mark.parametrize("failure", [httpx.Response(503), httpx.ConnectTimeout("t")])
async def test_retries_transient_failure(client, api, failure):
    route = api.get(RESOURCE).mock(side_effect=[failure, httpx.Response(200, json=[])])
    assert await client.query("32sa-8pi3") == []
    assert route.call_count == 2


async def test_gives_up_after_one_retry(client, api):
    route = api.get(RESOURCE).respond(429)
    with pytest.raises(SocrataError, match="demasiadas"):
        await client.query("32sa-8pi3")
    assert route.call_count == 2


@pytest.mark.parametrize("token", [None, "token-de-prueba"])
async def test_optional_token(api, token):
    route = api.get(RESOURCE).respond(json=[])
    async with SocrataClient(app_token=token) as c:
        await c.query("32sa-8pi3")
    assert route.calls.last.request.headers.get("X-App-Token") == token
