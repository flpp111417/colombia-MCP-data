"""Controlador web: recibe las peticiones del navegador, usa los modelos y responde."""

import json
from pathlib import Path
from urllib.parse import urlsplit

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse
from starlette.routing import Route

from ..models.chat import MAX_QUESTION, ChatError, ChatService
from ..models.limits import LimitExceeded, UsageLimiter, request_client
from ..models.popular import PopularDatasets
from ..models.socrata import SocrataError

VIEWS_DIR = Path(__file__).parent.parent / "views"
VIEW_FILES = {
    "/": "index.html",
    "/styles.css": "styles.css",
    "/app.js": "app.js",
    "/robots.txt": "robots.txt",
}
VIEW_HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}
MAX_BODY = 8_192


async def health(_: Request) -> JSONResponse:
    return JSONResponse({"status": "ok"})


async def show_view(request: Request) -> FileResponse:
    return FileResponse(VIEWS_DIR / VIEW_FILES[request.url.path], headers=VIEW_HEADERS)


async def list_popular(request: Request) -> JSONResponse:
    popular: PopularDatasets = request.app.state.popular
    try:
        return JSONResponse(await popular.today())
    except SocrataError as e:
        return JSONResponse({"error": str(e)}, status_code=503)


async def chat_status(request: Request) -> JSONResponse:
    limiter: UsageLimiter = request.app.state.limiter
    client = request_client(request.headers)
    return JSONResponse(
        {
            "available": request.app.state.chat.available,
            "remaining_questions": limiter.remaining_questions(client),
        }
    )


async def ask(request: Request) -> JSONResponse:
    limiter: UsageLimiter = request.app.state.limiter
    chat: ChatService = request.app.state.chat
    client = request_client(request.headers)
    try:
        limiter.count_call(client)
        _require_same_site(request)
        question = await _read_question(request)
        with limiter.question_slot(client):
            answer = await chat.answer(question)
    except LimitExceeded as e:
        return JSONResponse({"error": str(e)}, status_code=429)
    except ChatError as e:
        return JSONResponse({"error": str(e)}, status_code=e.status)
    return JSONResponse(
        {"answer": answer, "remaining_questions": limiter.remaining_questions(client)}
    )


def _require_same_site(request: Request) -> None:
    # Los navegadores siempre envían Origin en un POST. Esto descarta otras páginas y los
    # bots sencillos; a los que falsifican la cabecera los frenan los límites.
    origin = urlsplit(request.headers.get("origin", "")).netloc
    if not origin or origin != request.headers.get("host"):
        raise ChatError("Haz tu pregunta desde la página del chat.", 403)


async def _read_question(request: Request) -> str:
    # Exigir JSON impide que otra página web gaste el cupo de sus visitantes.
    content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if content_type != "application/json":
        raise ChatError("La pregunta debe enviarse como JSON.", 415)
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise ChatError("La pregunta es demasiado larga.", 413)
    try:
        question = json.loads(body)["question"].strip()
    except (ValueError, LookupError, TypeError, AttributeError) as e:
        raise ChatError("Falta la pregunta.", 400) from e
    if not question:
        raise ChatError("Escribe una pregunta.", 400)
    if len(question) > MAX_QUESTION:
        raise ChatError(f"La pregunta admite hasta {MAX_QUESTION} caracteres.", 413)
    return question


routes = [
    Route("/health", health),
    Route("/api/popular", list_popular),
    Route("/api/chat", chat_status, methods=["GET"]),
    Route("/api/chat", ask, methods=["POST"]),
    *(Route(path, show_view) for path in VIEW_FILES),
]
