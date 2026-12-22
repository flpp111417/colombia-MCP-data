# Seguimiento del proyecto

Servidor MCP para consultar los Datos Abiertos de Colombia (datos.gov.co), con instalación local y una demo pública limitada por IP.

> Este archivo será público. No escribir aquí claves, tokens, correos ni datos personales.

**Última actualización:** 2026-12-22 · **Siguiente:** fase 6

## Fases

Estados: ⬜ pendiente · 🟡 en curso · ✅ hecho · ⛔ bloqueado

| # | Fase | Responsable | Estado |
|---|---|---|---|
| 0 | Crear proyecto y seguimiento | Claude | ✅ |
| 1 | Cliente de datos.gov.co con pruebas | Claude | ✅ |
| 2 | Herramientas y prompt MCP; prueba local por stdio | Claude | ✅ |
| 3 | Límites de la demo y servidor HTTP, con pruebas | Claude | ✅ |
| 4 | README, licencia, CI, Dependabot y `render.yaml` | Claude | ✅ |
| 5 | Crear el repositorio en GitHub y autenticarse | Autor, con guía | ✅ |
| 6 | Revisar secretos, primer commit y push | Claude, con confirmación | ⬜ |
| 7 | Despliegue en Render | Autor, con guía | ⬜ |
| 8 | Verificar la demo y publicar su URL | Claude | ⬜ |

## Decisiones

| Decisión | Por qué |
|---|---|
| Python en vez de TypeScript | Hay experiencia previa con MCP en Python y Render lo ejecuta con `uv`. |
| SDK `mcp` versión 2 | Es la versión estable actual. Se limita a `<3` para evitar cambios incompatibles. |
| Demo sin login ni clave | Reemplaza el plan inicial de usar WorkOS. Probar debe ser fácil, y quien quiera más uso lo instala. Una clave pública no frenaría a los bots. |
| 3 consultas de datos al día por IP | Cuentan `query_dataset` y `get_trm`. El servidor no ve preguntas, solo herramientas; buscar y describir no gastan cupo. |
| Límites en memoria | Bastan con una sola instancia y evitan guardar IP. A cambio, se reinician con el servicio. |
| Render, plan gratuito | Despliega desde GitHub. A cambio, se suspende tras 15 minutos sin uso. |
| Sin *API Key* de datos.gov.co | Leer datos públicos no la necesita y actúa en nombre de la cuenta. Si hace falta más cuota, se usará un *App Token*, que solo identifica la aplicación. |
| Identificadores en inglés, textos en español | El código sigue la convención habitual; las descripciones y la documentación son para usuarios hispanohablantes. Los campos de la API conservan su nombre original. |

## Pendientes por confirmar

- [ ] Comprobar en Render que el cliente no puede falsificar `CF-Connecting-IP` (fase 8, antes de publicar la URL).
- [ ] Si Render pide tarjeta (fase 7).
- [ ] Revocar la *API Key* de datos.gov.co que se compartió por chat (autor).
- [ ] Opcional: crear un *App Token* en datos.gov.co antes de desplegar (autor).

## Problemas encontrados

- **Zona horaria en Windows:** no trae la base de zonas y el servidor no habría arrancado. Se usa el desfase fijo de Colombia (UTC-5).

## Bitácora

### 2026-12-22 · Fase 0: crear proyecto

- **Qué se hizo:** proyecto Python con `uv`, dependencias, `.gitignore` y este archivo.
- **Por qué:** `uv.lock` fija versiones exactas, para que el equipo local, las pruebas y Render usen lo mismo. `.gitignore` excluye `.env` desde el inicio, para no publicar claves por accidente.
- **Dependencias:** `mcp` (protocolo), `httpx` (consultar la API), `pyjwt` (validar el login) y `uvicorn` (servidor web). En desarrollo: `pytest`, `respx` (simular la API) y `ruff` (revisar el código).
- **Comprobación:** `mcp` 2.4.0 instalado; las clases para el servidor, el cliente de pruebas y el login se importan sin errores.

### 2026-12-22 · Fase 1: cliente de datos.gov.co

- **Qué se hizo:** `socrata.py`, con búsqueda en el catálogo, descripción de datasets, consultas y TRM por fecha.
- **Por qué:** separarlo de MCP permite probarlo solo y saber si un fallo viene de la API o del servidor.
- **Protecciones:** ids validados antes de salir a la red, máximo 100 filas, 20 segundos de espera por intento y un solo reintento ante fallos temporales.
- **Comprobación:** `ruff` sin avisos, 19 pruebas simuladas y 4 contra la API real, todas correctas.

### 2026-12-22 · Fase 2: herramientas y prompt MCP

- **Qué se hizo:** `server.py`, con `search_datasets`, `describe_dataset`, `query_dataset`, `get_trm` y el prompt `explore_topic`. El servidor quedó registrado en Claude Code como `datos-colombia`, solo para esta carpeta.
- **Por qué:** `server.py` solo traduce entre MCP y `socrata.py`; la lógica de la API sigue en un único lugar. Los errores de Socrata se convierten en `ToolError`, porque el SDK oculta el detalle de los demás y el modelo no podría corregir su consulta.
- **Detalles:** las herramientas se declaran de solo lectura. `query_dataset` avisa si puede haber más filas. Sin fecha, `get_trm` devuelve la última TRM publicada, que puede ser la del día hábil siguiente; para la de hoy hay que indicar la fecha.
- **Dependencias:** `pydantic` pasa a ser directa, porque describe y valida los argumentos.
- **Comprobación:** `ruff` sin avisos, 31 pruebas simuladas y 4 contra la API real, todas correctas. Las cuatro herramientas también respondieron por stdio con datos reales.

### 2026-12-22 · Fase 3: límites y servidor HTTP

- **Qué se hizo:** `limits.py` y `create_http_app()`, con 3 consultas diarias por IP, 30 usos por minuto por IP y 500 consultas diarias en total.
- **Por qué:** el límite por IP reparte la demo y el total la protege si alguien cambia de IP. Las consultas fallidas se devuelven. Por stdio no hay límites.
- **IP del cliente:** se lee de `CF-Connecting-IP`. `X-Forwarded-For` se descarta porque puede conservar un valor inventado por el cliente.
- **Dependencias:** se quitó `pyjwt`, que era para el login, y `starlette` pasa a ser directa.
- **Comprobación:** 53 pruebas simuladas y 4 contra la API real, correctas. Con un servidor HTTP local, la cuarta consulta se rechazó y la búsqueda siguió funcionando.

### 2026-12-22 · Fase 4: archivos para publicar

- **Qué se hizo:** `README.md`, `LICENSE` (MIT), `.env.example`, CI, Dependabot y `render.yaml`.
- **Por qué:** cualquiera puede instalarlo o desplegar su copia, y Render solo publica cambios que pasen las pruebas.
- **Comprobación:** los YAML son válidos y el paquete se instala en un entorno limpio. CI y `render.yaml` se probarán de verdad en las fases 6 y 7.

### 2026-12-22 · Fase 5: repositorio en GitHub

- **Qué se hizo:** repositorio público vacío `colombia-MCP-data` y conexión por SSH.
- **Por qué:** SSH permite subir cambios sin escribir contraseñas ni tokens en el proyecto. El paquete conserva el nombre `datos-colombia-mcp`.
- **Comprobación:** GitHub reconoce la clave y los enlaces del README apuntan al repositorio.
