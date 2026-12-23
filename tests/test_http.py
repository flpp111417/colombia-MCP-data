"""Pruebas del sitio público por HTTP: MCP y chat, con la API y el LLM simulados."""

import asyncio
import json

import httpx
import pytest
import respx
from mcp import Client

from datos_colombia_mcp.models import chat
from datos_colombia_mcp.models.chat import (
    ADMIN_MESSAGE,
    BUSY_MESSAGE,
    DEFAULT_BASE_URL,
    FAILED_MESSAGE,
    MAX_ROUNDS,
)
from datos_colombia_mcp.models.socrata import BASE_URL
from datos_colombia_mcp.server import create_http_app, mcp

pytestmark = pytest.mark.anyio
RESOURCE = f"{BASE_URL}/resource/32sa-8pi3.json"
LLM = f"{DEFAULT_BASE_URL}/chat/completions"
HOST = "demo.example.com"
IP = "203.0.113.7"
TRM_ROW = {
    "valor": "3445.69",
    "vigenciadesde": "2026-12-19T00:00:00.000",
    "vigenciahasta": "2026-12-21T00:00:00.000",
}


def llm_text(text):
    return httpx.Response(
        200, json={"choices": [{"message": {"role": "assistant", "content": text}}]}
    )


def llm_call(name="get_trm", arguments="{}"):
    call = {
        "id": "call_1",
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }
    message = {"role": "assistant", "content": None, "tool_calls": [call]}
    return httpx.Response(200, json={"choices": [{"message": message}]})


@pytest.fixture
def api():
    with respx.mock(assert_all_called=False) as mock:
        mock.get(RESOURCE).respond(json=[TRM_ROW])
        mock.post(LLM).mock(return_value=llm_text("Hola"))
        yield mock


@pytest.fixture
def settings(monkeypatch):
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", HOST)
    monkeypatch.setenv("LLM_API_KEY", "clave-de-prueba")
    return monkeypatch


@pytest.fixture
async def http(api, settings):
    app = create_http_app()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url=f"https://{HOST}"
        ) as client,
    ):
        yield client


async def call_mcp(http, ip=IP):
    response = await http.post(
        "/mcp",
        headers={
            "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-06-18",
            "CF-Connecting-IP": ip,
        },
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "get_trm", "arguments": {}},
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["result"]


async def ask(http, question="¿Cuál es la TRM?", ip=IP, **headers):
    return await http.post(
        "/api/chat",
        json={"question": question},
        headers={"CF-Connecting-IP": ip, "Origin": f"https://{HOST}", **headers},
    )


async def remaining(http, ip=IP):
    response = await http.get("/api/chat", headers={"CF-Connecting-IP": ip})
    return response.json()["remaining_questions"]


async def test_health(http):
    response = await http.get("/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


async def test_page_is_served_with_security_headers(http):
    response = await http.get("/")
    assert response.status_code == 200
    assert "Tu pregunta" in response.text
    assert "default-src 'none'" in response.headers["content-security-policy"]


@pytest.mark.parametrize(
    ("path", "content_type"),
    [
        ("/", "text/html"),
        ("/styles.css", "text/css"),
        ("/app.js", "text/javascript"),
        ("/robots.txt", "text/plain"),
    ],
)
async def test_view_files_have_the_right_type(http, path, content_type):
    response = await http.get(path)
    assert response.status_code == 200
    assert response.headers["content-type"].startswith(content_type)


async def test_popular_datasets(http, api):
    resource = {"id": "32sa-8pi3", "name": "TRM"}
    route = api.get(f"{BASE_URL}/api/catalog/v1")
    route.respond(400)
    assert (await http.get("/api/popular")).status_code == 503
    http_app = create_http_app()
    route.respond(json={"results": [{"resource": resource}]})
    transport = httpx.ASGITransport(app=http_app)
    async with httpx.AsyncClient(transport=transport, base_url=f"https://{HOST}") as other:
        response = await other.get("/api/popular")
    assert response.json()["datasets"][0]["id"] == "32sa-8pi3"


async def test_unknown_host_is_rejected(http):
    response = await http.post("/mcp", headers={"Host": "evil.example"}, json={})
    assert response.status_code == 421


async def test_mcp_has_no_daily_limit_and_does_not_use_chat_quota(http):
    for _ in range(10):
        assert not (await call_mcp(http)).get("isError")
    assert await remaining(http) == 3


async def test_mcp_bursts_are_rejected_per_client(http):
    for _ in range(30):
        await call_mcp(http)
    rejected = await call_mcp(http)
    # Si cambia el minuto durante la prueba, el contador se reinicia: se repite la ráfaga.
    for _ in range(30):
        if rejected.get("isError"):
            break
        rejected = await call_mcp(http)
    assert "Espera un minuto" in rejected["content"][0]["text"]
    assert not (await call_mcp(http, ip="203.0.113.8")).get("isError")


async def test_local_use_has_no_limit(api):
    async with Client(mcp) as client:
        for _ in range(40):
            assert not (await client.call_tool("get_trm", {})).is_error


async def test_chat_uses_tools_and_answers(http, api):
    route = api.post(LLM).mock(side_effect=[llm_call(), llm_text("La TRM es 3.445,69.")])
    response = await ask(http)
    assert response.json() == {"answer": "La TRM es 3.445,69.", "remaining_questions": 2}
    first, second = (json.loads(c.request.content) for c in route.calls)
    assert {t["function"]["name"] for t in first["tools"]} == {
        "search_datasets",
        "describe_dataset",
        "query_dataset",
        "get_trm",
    }
    assert second["messages"][-1]["role"] == "tool"
    assert "3445.69" in second["messages"][-1]["content"]
    assert route.calls.last.request.headers["authorization"] == "Bearer clave-de-prueba"


async def test_fourth_question_is_rejected(http):
    for _ in range(3):
        assert (await ask(http)).status_code == 200
    rejected = await ask(http, **{"X-Forwarded-For": "198.51.100.1"})
    assert rejected.status_code == 429
    assert "tus 3 preguntas" in rejected.json()["error"]
    assert (await ask(http, ip="203.0.113.8")).status_code == 200


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (httpx.Response(401), ADMIN_MESSAGE),
        (httpx.Response(402), ADMIN_MESSAGE),
        (httpx.Response(403), ADMIN_MESSAGE),
        (httpx.Response(404), ADMIN_MESSAGE),
        (httpx.Response(429, text="Insufficient quota"), ADMIN_MESSAGE),
        (httpx.Response(429, text="Too Many Requests"), BUSY_MESSAGE),
        (httpx.Response(500), FAILED_MESSAGE),
        (httpx.Response(200, text="no es json"), FAILED_MESSAGE),
        (httpx.Response(200, json={"choices": []}), FAILED_MESSAGE),
        (httpx.ConnectTimeout("t"), FAILED_MESSAGE),
    ],
)
async def test_provider_failures_are_explained_and_refunded(http, api, failure, message):
    api.post(LLM).mock(side_effect=[failure])
    response = await ask(http)
    assert response.status_code in {502, 503}
    assert response.json() == {"error": message}
    assert await remaining(http) == 3


async def test_slow_answers_time_out_and_are_refunded(http, api, monkeypatch):
    async def slow(_):
        await asyncio.sleep(5)

    monkeypatch.setattr(chat, "TOTAL_TIMEOUT", 0.2)
    api.post(LLM).mock(side_effect=slow)
    response = await ask(http)
    assert (response.status_code, response.json()) == (504, {"error": FAILED_MESSAGE})
    assert await remaining(http) == 3


@pytest.mark.parametrize("origin", ["", "null", "https://evil.example"])
async def test_questions_from_outside_the_page_are_rejected(http, api, origin):
    assert (await ask(http, Origin=origin)).status_code == 403
    assert not api.calls
    assert await remaining(http) == 3


async def test_repeated_failures_stop_reaching_the_model(http, api):
    route = api.post(LLM).mock(return_value=httpx.Response(500))
    statuses = [(await ask(http)).status_code for _ in range(10)]
    assert statuses == [502] * 6 + [429] * 4
    assert route.call_count == 6


async def test_many_ips_cannot_exceed_the_model_rate(http, api):
    route = api.post(LLM).mock(return_value=llm_text("Hola"))
    questions = (ask(http, ip=f"198.51.100.{i}") for i in range(50))
    statuses = [r.status_code for r in await asyncio.gather(*questions)]
    assert (statuses.count(200), statuses.count(503)) == (30, 20)
    assert route.call_count == 30


async def test_chat_without_key_is_unavailable_but_mcp_works(api, settings):
    settings.delenv("LLM_API_KEY")
    app = create_http_app()
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url=f"https://{HOST}") as http,
    ):
        assert (await http.get("/api/chat")).json()["available"] is False
        assert (await ask(http)).json() == {"error": ADMIN_MESSAGE}
        assert not (await call_mcp(http)).get("isError")


@pytest.mark.parametrize(
    ("name", "arguments", "expected"),
    [
        ("get_trm", "{no es json", "JSON válido"),
        ("get_trm", "[]", "objeto JSON"),
        ("get_trm", '{"on_date": "ayer"}', "on_date"),
        ("no_existe", "{}", "no_existe"),
    ],
)
async def test_bad_tool_calls_are_returned_to_the_model(
    http, api, name, arguments, expected
):
    route = api.post(LLM).mock(side_effect=[llm_call(name, arguments), llm_text("Listo")])
    assert (await ask(http)).json()["answer"] == "Listo"
    assert (
        expected in json.loads(route.calls.last.request.content)["messages"][-1]["content"]
    )


async def test_tool_rounds_are_limited(http, api):
    route = api.post(LLM).mock(side_effect=[llm_call()] * MAX_ROUNDS + [llm_text("Fin")])
    assert (await ask(http)).json()["answer"] == "Fin"
    assert "tools" not in json.loads(route.calls.last.request.content)


async def test_empty_answer_is_asked_again(http, api):
    route = api.post(LLM).mock(side_effect=[llm_text(""), llm_text("Listo")])
    assert (await ask(http)).json()["answer"] == "Listo"
    assert route.call_count == 2


async def test_always_empty_answers_fail_and_are_refunded(http, api):
    route = api.post(LLM).mock(return_value=llm_text(""))
    assert (await ask(http)).json() == {"error": FAILED_MESSAGE}
    assert route.call_count == MAX_ROUNDS + 1
    assert await remaining(http) == 3


async def test_markdown_marks_are_removed(http, api):
    api.post(LLM).mock(return_value=llm_text("**Bogotá**: `5`\n- Cali: 2 * 3"))
    assert (await ask(http)).json()["answer"] == "Bogotá: 5\n- Cali: 2 * 3"


async def test_thinking_is_hidden(http, api):
    api.post(LLM).mock(return_value=llm_text("<think>secreto</think>\nRespuesta"))
    assert (await ask(http)).json()["answer"] == "Respuesta"


@pytest.mark.parametrize(
    ("request_options", "status"),
    [
        ({"data": {"question": "hola"}}, 415),
        ({"json": {}}, 400),
        ({"json": []}, 400),
        ({"json": {"question": 5}}, 400),
        ({"json": {"question": "  "}}, 400),
        ({"json": {"question": "x" * 501}}, 413),
        ({"json": {"question": "x" * 9000}}, 413),
    ],
)
async def test_invalid_questions_do_not_reach_the_model(http, api, request_options, status):
    response = await http.post(
        "/api/chat", headers={"Origin": f"https://{HOST}"}, **request_options
    )
    assert response.status_code == status
    assert not api.calls
    assert await remaining(http) == 3
