"""Pruebas contra la API real. Ejecutar con: uv run pytest -m live"""

from datetime import date

import pytest

from datos_colombia_mcp.models.socrata import SocrataClient, SocrataError

pytestmark = [pytest.mark.anyio, pytest.mark.live]


@pytest.fixture
async def client():
    async with SocrataClient() as c:
        yield c


async def test_search(client):
    results = await client.search("calidad aire", 3)
    assert 1 <= len(results) <= 3
    assert all(r["id"] and r["name"] for r in results)


async def test_most_viewed_are_sorted(client):
    views = [d["weekly_views"] for d in await client.most_viewed(10)]
    assert len(views) == 10
    assert views == sorted(views, reverse=True) and views[-1] > 0


async def test_describe(client):
    fields = {c["field"] for c in (await client.describe("32sa-8pi3"))["columns"]}
    assert {"valor", "vigenciadesde", "vigenciahasta"} <= fields


async def test_trm_sunday_and_latest(client):
    sunday = await client.trm(date(2026, 12, 20))
    assert sunday["value"] == 3445.69
    assert (await client.trm())["valid_from"] >= sunday["valid_from"]


async def test_unknown_column(client):
    with pytest.raises(SocrataError, match="No such column"):
        await client.query("32sa-8pi3", where="noexiste=1")
