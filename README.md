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

Es la opción recomendada: corre en tu equipo y no tiene el límite de la demo. Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/) y Git.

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

## Demo en línea

Próximamente: una URL pública para probarlo sin instalar nada, con estos límites:

- **3 consultas de datos al día por IP** (`query_dataset` y `get_trm`). Buscar y describir datasets no gasta cupo. Una pregunta compleja puede usar más de una consulta.
- 30 usos por minuto por IP y 500 consultas al día entre todos.
- Las personas que comparten red comparten cupo. También puede pasar en claude.ai, que se conecta desde servidores de Anthropic.
- Tras 15 minutos sin uso se suspende, y la primera conexión puede tardar cerca de un minuto.

Las IP se usan solo en memoria para contar; el servidor no las guarda.

## Desplegar tu propia copia

Haz un fork y, en [Render](https://render.com), elige *New → Blueprint* y tu repositorio: `render.yaml` ya trae la configuración. Los límites se cambian con las variables de `.env.example`.

El límite por IP confía en la cabecera `CF-Connecting-IP`, que escribe la red de Render. En otro hosting, comprueba que el cliente no pueda falsificarla.

## Desarrollo

```bash
uv sync
uv run pytest            # pruebas con la API simulada
uv run pytest -m live    # pruebas contra la API real
uv run ruff check .

# Demo en local: http://127.0.0.1:8000/mcp
uv run uvicorn datos_colombia_mcp.server:create_http_app --factory
```

- `socrata.py`: cliente de la API de datos.gov.co.
- `server.py`: herramientas MCP y aplicación HTTP.
- `limits.py`: límites de la demo.

El avance y las decisiones están en [SEGUIMIENTO.md](SEGUIMIENTO.md).

## Datos y licencia

Los datos provienen de [datos.gov.co](https://www.datos.gov.co) y pertenecen a las entidades que los publican, cada uno con su licencia. Muchos están desactualizados: revisa la fecha antes de usarlos.

El código se distribuye con licencia [MIT](LICENSE).
