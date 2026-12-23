"""Pruebas de la lista diaria de los datasets más vistos, con la API simulada."""

from datetime import datetime, timedelta

import httpx
import pytest
import respx

from datos_colombia_mcp.models.chat import MAX_QUESTION
from datos_colombia_mcp.models.limits import BOGOTA
from datos_colombia_mcp.models.popular import QUESTIONS, PopularDatasets
from datos_colombia_mcp.models.socrata import BASE_URL, SocrataError

pytestmark = pytest.mark.anyio


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 22, 12, 0, tzinfo=BOGOTA)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def catalog():
    with respx.mock(base_url=BASE_URL) as mock:
        yield mock.get("/api/catalog/v1").respond(json=results("32sa-8pi3"))


def results(dataset_id, name="Un dataset"):
    resource = {
        "id": dataset_id,
        "name": name,
        "page_views": {"page_views_last_week": 3750},
    }
    return {"results": [{"resource": resource}]}


async def test_lists_most_viewed_with_a_question(catalog, clock):
    today = await PopularDatasets(now=clock).today()
    [dataset] = today["datasets"]
    assert today["updated_on"] == "2026-12-22"
    assert (dataset["id"], dataset["weekly_views"]) == ("32sa-8pi3", 3750)
    assert dataset["question"] == QUESTIONS["32sa-8pi3"]
    params = catalog.calls.last.request.url.params
    assert (params["order"], params["limit"]) == ("page_views_last_week", "10")


async def test_unknown_dataset_gets_a_general_question_that_fits(catalog, clock):
    catalog.respond(json=results("abcd-1234", "x" * 900))
    [dataset] = (await PopularDatasets(now=clock).today())["datasets"]
    assert "abcd-1234" in dataset["question"]
    assert len(dataset["question"]) <= MAX_QUESTION


async def test_refreshes_once_a_day(catalog, clock):
    popular = PopularDatasets(now=clock)
    for _ in range(3):
        await popular.today()
    assert catalog.call_count == 1
    clock.now += timedelta(days=1)
    assert (await popular.today())["updated_on"] == "2026-12-23"
    assert catalog.call_count == 2


async def test_keeps_last_list_when_refresh_fails_and_waits_to_retry(catalog, clock):
    popular = PopularDatasets(now=clock)
    await popular.today()
    catalog.mock(return_value=httpx.Response(400))
    clock.now += timedelta(days=1)
    for _ in range(3):
        assert (await popular.today())["updated_on"] == "2026-12-22"
    assert catalog.call_count == 2
    catalog.respond(json=results("32sa-8pi3"))
    clock.now += timedelta(minutes=5)
    assert (await popular.today())["updated_on"] == "2026-12-23"


async def test_fails_clearly_without_any_list(catalog, clock):
    catalog.mock(return_value=httpx.Response(400))
    with pytest.raises(SocrataError, match="no está disponible"):
        await PopularDatasets(now=clock).today()
