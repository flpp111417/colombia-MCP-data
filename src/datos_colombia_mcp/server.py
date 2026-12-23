"""Punto de entrada: une modelos y controladores, por stdio o como sitio web."""

import os

from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette

from .controllers.tools import INSTRUCTIONS, mcp
from .controllers.web import routes
from .models.chat import ChatService
from .models.limits import UsageLimiter
from .models.popular import PopularDatasets


def create_http_app() -> Starlette:
    """Crea el sitio público: chat en / y MCP en /mcp. Lo ejecuta uvicorn con --factory."""
    hostname = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
    allowed_hosts = [hostname] if hostname else ["127.0.0.1:*", "localhost:*"]
    app = mcp.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(allowed_hosts=allowed_hosts),
    )
    app.router.routes.extend(routes)
    app.state.limiter = UsageLimiter.from_env()
    app.state.chat = ChatService.from_env(mcp, INSTRUCTIONS, app.state.limiter)
    app.state.popular = PopularDatasets(app_token=os.environ.get("SOCRATA_APP_TOKEN"))
    return app


def main() -> None:
    mcp.run("stdio")
