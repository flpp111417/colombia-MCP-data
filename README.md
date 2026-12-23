# datos-colombia-mcp

Servidor [MCP](https://modelcontextprotocol.io) para que tu asistente de IA consulte los [Datos Abiertos de Colombia](https://www.datos.gov.co): la TRM y miles de datasets públicos. Es de solo lectura y no necesita cuenta ni clave.

> Proyecto independiente, sin relación oficial con datos.gov.co ni con el Gobierno de Colombia.

## Qué le puedes preguntar

- "¿Cuál es la TRM de hoy?"
- "Busca datos de calidad del aire en Bucaramanga"
- "¿Qué columnas tiene el dataset 58ct-h586 y de cuándo son sus datos?"

| Herramienta | Qué hace |
|---|---|
| `search_datasets` | Busca datasets por palabras clave. |
| `describe_dataset` | Muestra columnas, entidad, licencia y fecha de los datos. |
| `query_dataset` | Filtra, ordena y agrupa filas con [SoQL](https://dev.socrata.com/docs/queries/). Máximo 100 por consulta. |
| `get_trm` | Devuelve la TRM vigente en una fecha, o la última publicada. |

También incluye el prompt `explore_topic`, que guía la exploración de un tema.

## Instalación

Es la opción recomendada: corre en tu equipo, con tu propia IA y sin límites nuestros. Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/) y Git.

**Claude Code**

```bash
claude mcp add datos-colombia -- uvx --from git+https://github.com/flpp111417/colombia-MCP-data datos-colombia-mcp
```

**Claude Desktop** (`claude_desktop_config.json`) y **Cursor** (`~/.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "datos-colombia": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/flpp111417/colombia-MCP-data", "datos-colombia-mcp"]
    }
  }
}
```

**VS Code** (`.vscode/mcp.json`)

```json
{
  "servers": {
    "datos-colombia": {
      "type": "stdio",
      "command": "uvx",
      "args": ["--from", "git+https://github.com/flpp111417/colombia-MCP-data", "datos-colombia-mcp"]
    }
  }
}
```

## Sitio en línea

**[datos-colombia-mcp.onrender.com](https://datos-colombia-mcp.onrender.com)** ofrece dos formas de uso. Para conectar el MCP en Claude Code:

```bash
claude mcp add --transport http datos-colombia https://datos-colombia-mcp.onrender.com/mcp
```

| | Chat web (`/`) | MCP (`/mcp`) |
|---|---|---|
| Para quién | Cualquiera, desde el navegador | Quien ya usa una IA compatible con MCP |
| Quién pone la IA | El sitio | Tú |
| Límite diario | **3 preguntas por IP** y 100 entre todos | Ninguno |
| Límite por minuto | 30 usos por IP | 30 usos por IP |

- El chat sugiere preguntas por tema y muestra los 10 datasets más vistos en datos.gov.co durante la última semana. Esa lista se renueva cada día.
- Para no saturar la clave, el chat hace como máximo 30 peticiones por minuto a la IA entre todos los visitantes. Una pregunta usa unas 4.
- Las preguntas que fallan no se descuentan, hasta 6 intentos al día por IP. Cada pregunta es independiente: el chat no recuerda las anteriores.
- Las personas que comparten red comparten cupo.
- Tras 15 minutos sin uso se suspende, y la primera visita puede tardar cerca de un minuto.
- Las preguntas del chat se envían al proveedor de IA. El sitio no guarda preguntas ni IP: las IP se usan solo en memoria para contar.

## Desplegar tu propia copia

1. Haz un fork y, en [Render](https://render.com), elige *New → Blueprint* y tu repositorio: `render.yaml` ya trae la configuración.
2. Cuando Render la pida, pega en `LLM_API_KEY` una clave de [NVIDIA](https://build.nvidia.com). Sin ella, el chat se desactiva y el MCP funciona igual. Nunca la escribas en el código.

El plan gratuito de NVIDIA es para pruebas y desarrollo. Para cambiar de proveedor bastan `LLM_BASE_URL`, `LLM_MODEL` y `LLM_API_KEY`: sirve cualquiera compatible con la API de chat de OpenAI, con un modelo que admita herramientas. Los límites también se cambian con las variables de `.env.example`.

El límite por IP confía en la cabecera `CF-Connecting-IP`, que escribe la red de Render. En otro hosting, comprueba que el cliente no pueda falsificarla.

## Desarrollo

```bash
uv sync
uv run pytest            # pruebas con la API simulada
uv run pytest -m live    # pruebas contra la API real
uv run ruff check .

# Sitio en local: http://127.0.0.1:8000 (MCP en /mcp)
# Para el chat: cp .env.example .env, y escribe tu clave en .env
uv run --env-file .env uvicorn datos_colombia_mcp.server:create_http_app --factory
```

### Arquitectura

El código sigue el patrón MVC, en `src/datos_colombia_mcp`:

| Capa | Archivos | Responsabilidad |
|---|---|---|
| Modelo (`models/`) | `socrata.py`, `popular.py`, `chat.py`, `limits.py` | Datos y reglas: API de datos.gov.co, los más vistos, conversación con la IA y límites. |
| Vista (`views/`) | `index.html`, `styles.css`, `app.js` | Lo que ve el visitante. |
| Controlador (`controllers/`) | `tools.py`, `web.py` | Reciben las peticiones, por MCP o por HTTP, y llaman a los modelos. |

`server.py` une las piezas y arranca el servidor. El chat es un cliente MCP del propio servidor: usa las mismas herramientas que cualquier otra IA.

El avance y las decisiones están en [SEGUIMIENTO.md](SEGUIMIENTO.md).

## Datos y licencia

Los datos provienen de [datos.gov.co](https://www.datos.gov.co) y pertenecen a las entidades que los publican, cada uno con su licencia. Muchos están desactualizados: revisa la fecha antes de usarlos.

El código se distribuye con licencia [MIT](LICENSE).
