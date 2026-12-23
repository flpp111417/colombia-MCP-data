# datos-colombia-mcp

Pregúntale a los [Datos Abiertos de Colombia](https://www.datos.gov.co) en español: la TRM, contratos públicos, seguridad, salud y miles de datasets más.

**Pruébalo: [datos-colombia-mcp.onrender.com](https://datos-colombia-mcp.onrender.com)**

La primera visita puede tardar cerca de un minuto, mientras el servidor despierta.

## Dos formas de usarlo

| | Chat web | Servidor [MCP](https://modelcontextprotocol.io) |
|---|---|---|
| Para quién | Cualquiera, desde el navegador | Quien ya usa Claude, Cursor u otra IA |
| Quién pone la IA | El sitio | Tú |
| Límite diario | 3 preguntas por IP, 100 en total | Ninguno |

El chat envía tu pregunta a un proveedor de IA: no escribas datos personales. La IA puede equivocarse, así que verifica las cifras importantes en la fuente.

## Conectar el MCP a tu IA

En Claude Code:

```bash
claude mcp add --transport http datos-colombia https://datos-colombia-mcp.onrender.com/mcp
```

En otras aplicaciones, agrega un servidor HTTP con la URL `https://datos-colombia-mcp.onrender.com/mcp`. Admite 30 usos por minuto por IP.

<details>
<summary>Instalarlo en tu equipo, sin ese límite</summary>

Necesitas [uv](https://docs.astral.sh/uv/getting-started/installation/) y Git.

**Claude Code**

```bash
claude mcp add datos-colombia -- uvx --from git+https://github.com/flpp111417/colombia-MCP-data datos-colombia-mcp
```

**Claude Desktop** (`claude_desktop_config.json`) y **Cursor** (`~/.cursor/mcp.json`). En **VS Code** (`.vscode/mcp.json`), cambia `mcpServers` por `servers`.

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

</details>

### Herramientas

Todas son de solo lectura.

| Herramienta | Qué hace |
|---|---|
| `search_datasets` | Busca datasets por palabras clave. |
| `describe_dataset` | Muestra columnas, entidad, licencia y fecha de los datos. |
| `query_dataset` | Filtra, ordena y agrupa filas con [SoQL](https://dev.socrata.com/docs/queries/). |
| `get_trm` | Devuelve la TRM de una fecha. |

## Desarrollo

Python 3.13, con arquitectura MVC en `src/datos_colombia_mcp`:

| Carpeta | Responsabilidad |
|---|---|
| `models/` | Datos y reglas: API de datos.gov.co, IA y límites de uso. |
| `views/` | La página web. |
| `controllers/` | Herramientas MCP y rutas web. |

```bash
uv sync
cp .env.example .env    # escribe tu clave de IA en .env, nunca en .env.example
uv run --env-file .env uvicorn datos_colombia_mcp.server:create_http_app --factory
```

Abre http://127.0.0.1:8000. Sin clave, el chat se desactiva y el MCP funciona igual.

```bash
uv run pytest            # pruebas simuladas
uv run pytest -m live    # pruebas con datos.gov.co
uv run ruff check .
```

### Desplegar tu copia

1. Haz un fork.
2. En [Render](https://render.com), elige *New → Blueprint* y tu repositorio.
3. Pega en `LLM_API_KEY` tu clave de [NVIDIA](https://build.nvidia.com).

Para usar otro proveedor compatible con la API de OpenAI, o cambiar el modelo y los límites, ajusta las variables de [`.env.example`](.env.example). En otro hosting, comprueba que el cliente no pueda falsificar la cabecera `CF-Connecting-IP`: de ella depende el límite por IP.

Las decisiones y los problemas resueltos están en [SEGUIMIENTO.md](SEGUIMIENTO.md).

## Licencia

Código con licencia [MIT](LICENSE). Los datos pertenecen a las entidades que los publican, cada uno con su licencia. Proyecto independiente, sin relación oficial con datos.gov.co.
