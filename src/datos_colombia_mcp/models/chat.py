"""Chat web: un cliente MCP de este mismo servidor, con un LLM que elige las herramientas.

Funciona con proveedores compatibles con la API de chat de OpenAI. Por defecto, NVIDIA.
"""

import asyncio
import json
import logging
import os
import re
from typing import Any

import httpx
from mcp import Client, MCPError
from mcp.server import MCPServer

from .limits import LimitExceeded, UsageLimiter, bogota_now

DEFAULT_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
MAX_QUESTION = 500
MAX_ROUNDS = 6
MAX_CALLS_PER_ROUND = 4
MAX_TOOL_RESULT = 12_000
MAX_TOKENS = 4096
TOTAL_TIMEOUT = 90.0

ADMIN_MESSAGE = (
    "El chat no está disponible: "
    "el administrador debe recargar o renovar el servicio de IA."
)
BUSY_MESSAGE = "Hay mucha demanda en este momento. Intenta de nuevo en un minuto."
FAILED_MESSAGE = "El servicio de IA no pudo responder. Intenta de nuevo más tarde."

ANSWER_NOW = "Responde ya a mi pregunta en texto, con los datos que encontraste."

PROMPT = """\
Eres el asistente de una página que responde preguntas con los Datos Abiertos de Colombia.

{instructions}
Hoy es {today} en Colombia.

- Responde solo con datos obtenidos de las herramientas; no uses cifras de memoria.
- Si no encuentras el dato, dilo y sugiere otra búsqueda.
- Si la pregunta no trata de datos públicos de Colombia, explica qué puedes consultar.
- Cita la entidad, el nombre del dataset y la fecha de los datos.
- Responde en español, breve y en texto plano, sin Markdown ni tablas.
"""

logger = logging.getLogger(__name__)
_THINKING = re.compile(r"<think>.*?</think>", re.DOTALL)
_BOLD_OR_CODE = re.compile(r"\*\*|`")
_QUOTA_WORDS = ("quota", "credit", "billing", "insufficient")


class ChatError(Exception):
    """Fallo del chat, con un mensaje apto para mostrar y su código HTTP."""

    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


class ChatService:
    def __init__(
        self,
        server: MCPServer,
        instructions: str,
        limiter: UsageLimiter,
        api_key: str | None,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
    ):
        self._server = server
        self._instructions = instructions
        self._limiter = limiter
        self._api_key = api_key
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._model = model

    @classmethod
    def from_env(
        cls, server: MCPServer, instructions: str, limiter: UsageLimiter
    ) -> "ChatService":
        return cls(
            server,
            instructions,
            limiter,
            api_key=os.environ.get("LLM_API_KEY", "").strip() or None,
            base_url=os.environ.get("LLM_BASE_URL") or DEFAULT_BASE_URL,
            model=os.environ.get("LLM_MODEL") or DEFAULT_MODEL,
        )

    @property
    def available(self) -> bool:
        return self._api_key is not None

    async def answer(self, question: str) -> str:
        if not self.available:
            raise ChatError(ADMIN_MESSAGE, 503)
        try:
            async with asyncio.timeout(TOTAL_TIMEOUT):
                return await self._run(question)
        except TimeoutError as e:
            raise ChatError(FAILED_MESSAGE, 504) from e

    async def _run(self, question: str) -> str:
        prompt = PROMPT.format(
            instructions=self._instructions, today=bogota_now().date().isoformat()
        )
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": question},
        ]
        headers = {"Authorization": f"Bearer {self._api_key}"}
        async with (
            Client(self._server) as mcp_client,
            httpx.AsyncClient(timeout=60.0, headers=headers) as http,
        ):
            try:
                return await self._converse(http, mcp_client, messages)
            except ChatError as e:
                error = e
        # Se lanza aquí porque Client envuelve en un ExceptionGroup sus fallos.
        raise error

    async def _converse(
        self, http: httpx.AsyncClient, mcp_client: Client, messages: list[dict[str, Any]]
    ) -> str:
        tools = [
            {
                "type": "function",
                "function": {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.input_schema,
                },
            }
            for tool in (await mcp_client.list_tools()).tools
        ]
        for _ in range(MAX_ROUNDS):
            message = await self._complete(http, messages, tools)
            calls = (message.get("tool_calls") or [])[:MAX_CALLS_PER_ROUND]
            if not calls:
                if text := _clean_text(message):
                    return text
                # A veces el modelo termina de razonar sin escribir la respuesta.
                messages.append({"role": "user", "content": ANSWER_NOW})
                continue
            content = message.get("content") or ""
            messages.append({"role": "assistant", "content": content, "tool_calls": calls})
            for call in calls:
                result = await _run_tool(mcp_client, call["function"])
                messages.append(
                    {"role": "tool", "tool_call_id": call["id"], "content": result}
                )
        # Sin herramientas, el modelo debe responder con lo que ya encontró.
        messages.append({"role": "user", "content": ANSWER_NOW})
        if text := _clean_text(await self._complete(http, messages, None)):
            return text
        logger.error("El LLM no devolvió texto")
        raise ChatError(FAILED_MESSAGE, 502)

    async def _complete(
        self,
        http: httpx.AsyncClient,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "max_tokens": MAX_TOKENS,
            "temperature": 0.2,
        }
        if tools:
            body |= {"tools": tools, "tool_choice": "auto"}
        try:
            self._limiter.count_ai_call()
            response = await http.post(self._url, json=body)
        except LimitExceeded as e:
            raise ChatError(BUSY_MESSAGE, 503) from e
        except httpx.TransportError as e:
            logger.error("No fue posible conectar con el LLM: %s", type(e).__name__)
            raise ChatError(FAILED_MESSAGE, 502) from e
        if not response.is_success:
            logger.error("El LLM respondió %s", response.status_code)
            raise _provider_error(response)
        try:
            message = response.json()["choices"][0]["message"]
            for call in message.get("tool_calls") or []:
                call["id"], call["function"]["name"]
        except (ValueError, LookupError, TypeError, AttributeError) as e:
            logger.error("El LLM respondió con un formato inesperado")
            raise ChatError(FAILED_MESSAGE, 502) from e
        return message


def _provider_error(response: httpx.Response) -> ChatError:
    # 404: el proveedor retiró el modelo o la cuenta no tiene acceso a él.
    if response.status_code in {401, 402, 403, 404}:
        return ChatError(ADMIN_MESSAGE, 503)
    if response.status_code == 429:
        # Algunos proveedores usan 429 también cuando se acaba el saldo.
        if any(word in response.text.lower() for word in _QUOTA_WORDS):
            return ChatError(ADMIN_MESSAGE, 503)
        return ChatError(BUSY_MESSAGE, 503)
    return ChatError(FAILED_MESSAGE, 502)


async def _run_tool(mcp_client: Client, function: dict[str, Any]) -> str:
    try:
        arguments = json.loads(function.get("arguments") or "{}")
    except (ValueError, TypeError):
        return "Error: los argumentos no son JSON válido."
    if not isinstance(arguments, dict):
        return "Error: los argumentos deben ser un objeto JSON."
    try:
        result = await mcp_client.call_tool(function["name"], arguments)
    except MCPError as e:
        return f"Error: {e}"
    text = "\n".join(block.text for block in result.content if block.type == "text")
    if len(text) > MAX_TOOL_RESULT:
        return (
            text[:MAX_TOOL_RESULT] + "\n[Resultado recortado: pide menos filas o campos.]"
        )
    return text


def _clean_text(message: dict[str, Any]) -> str:
    text = _THINKING.sub("", message.get("content") or "")
    # La página muestra texto plano y el modelo a veces usa Markdown aunque no se le pida.
    return _BOLD_OR_CODE.sub("", text).strip()
