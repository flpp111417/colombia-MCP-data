# Seguimiento del proyecto

Servidor MCP para consultar los Datos Abiertos de Colombia (datos.gov.co), con instalación local, MCP por HTTP y un chat web limitado por IP.

> Este archivo será público. No escribir aquí claves, tokens, correos ni datos personales.

**Última actualización:** 2026-12-22 · **Siguiente:** mantenimiento

## Fases

Estados: ⬜ pendiente · 🟡 en curso · ✅ hecho · ⛔ bloqueado

| # | Fase | Estado |
|---|---|---|
| 0 | Crear proyecto y seguimiento | ✅ |
| 1 | Cliente de datos.gov.co con pruebas | ✅ |
| 2 | Herramientas y prompt MCP; prueba local por stdio | ✅ |
| 3 | Límites de la demo y servidor HTTP, con pruebas | ✅ |
| 4 | README, licencia, CI, Dependabot y `render.yaml` | ✅ |
| 5 | Crear el repositorio en GitHub y autenticarse | ✅ |
| 6 | Revisar secretos, primer commit y push | ✅ |
| 7 | MCP sin límite diario y chat web con IA | ✅ |
| 8 | Probar el chat con una clave de NVIDIA | ✅ |
| 9 | Arquitectura MVC, preguntas sugeridas y los más vistos | ✅ |
| 10 | Proteger la clave de IA contra bots y probar con la IA real | ✅ |
| 11 | Despliegue en Render | ✅ |
| 12 | Verificar el sitio y publicar su URL | ✅ |

## Decisiones

| Decisión | Por qué |
|---|---|
| Python en vez de TypeScript | Hay experiencia previa con MCP en Python y Render lo ejecuta con `uv`. |
| SDK `mcp` versión 2 | Es la versión estable actual. Se limita a `<3` para evitar cambios incompatibles. |
| Sitio sin login ni clave | Reemplaza el plan inicial de usar WorkOS. Probar debe ser fácil, y quien quiera más uso conecta su IA. |
| MCP sin límite diario | Cada persona paga su propia IA. Solo se frenan las ráfagas por minuto. |
| Chat con 3 preguntas al día por IP | Usa la clave de IA del autor. Cuenta preguntas reales y devuelve las que fallan. |
| NVIDIA, configurable | Tiene acceso gratuito para pruebas. El proveedor se cambia con variables, sin tocar el código. |
| El chat es un cliente MCP del propio servidor | Usa las mismas herramientas que cualquier otra IA, sin repetir código. |
| Arquitectura MVC | Separa datos y reglas, página y entrada de peticiones. MCP y web comparten los mismos modelos. |
| Los más vistos se renuevan una vez al día | Salen de las visitas semanales que publica datos.gov.co. Se guardan en memoria para no consultarlas en cada visita. |
| Límites en memoria | Bastan con una sola instancia y evitan guardar IP. A cambio, se reinician con el servicio. |
| Render, plan gratuito | Despliega desde GitHub. A cambio, se suspende tras 15 minutos sin uso. |
| Sin *API Key* de datos.gov.co | Leer datos públicos no la necesita y actúa en nombre de la cuenta. Si hace falta más cuota, se usará un *App Token*, que solo identifica la aplicación. |
| Identificadores en inglés, textos en español | El código sigue la convención habitual; las descripciones y la documentación son para usuarios hispanohablantes. Los campos de la API conservan su nombre original. |

## Pendientes por confirmar

- [ ] Cambiar la clave de NVIDIA antes de desplegar (autor).
- [ ] Si hay abuso, agregar una verificación contra bots como Cloudflare Turnstile.
- [ ] Revocar la *API Key* de datos.gov.co que se compartió por chat (autor).
- [ ] Opcional: crear un *App Token* en datos.gov.co antes de desplegar (autor).

## Problemas encontrados

- **Zona horaria en Windows:** no trae la base de zonas y el servidor no habría arrancado. Se usa el desfase fijo de Colombia (UTC-5).
- **Errores del chat ocultos:** el cliente del SDK envuelve las excepciones en un `ExceptionGroup`, y el visitante no veía el mensaje. Ahora se lanzan fuera de su bloque.
- **Cifras falsas de la IA:** contó filas en vez de sumar la columna `cantidad` y respondió 1.059 vehículos eléctricos en 2026; eran 48.010. Pedirlo en la descripción no bastó. Ahora `query_dataset` devuelve un aviso (`warnings`) junto a los datos, y la IA se corrige.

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

### 2026-12-22 · Fase 6: publicación en GitHub

- **Qué se hizo:** primer commit y push a `main`.
- **Comprobación:** CI correcto. El paquete se instala desde GitHub y sus cuatro herramientas responden.

### 2026-12-22 · Fase 7: MCP sin límite diario y chat web

- **Qué se hizo:** `/mcp` ya no tiene límite diario. En `/` hay un chat (`chat.py` e `index.html`) con 3 preguntas al día por IP y 50 en total. Las variables `DEMO_*` se reemplazan por `CHAT_*` y `CALLS_PER_MINUTE`.
- **Por qué:** quien conecta el MCP paga su propia IA; el chat usa la clave del autor, y por eso es lo que se limita.
- **Protecciones:** la clave solo vive en el servidor, cada pregunta tiene un máximo de herramientas y de tiempo, y las respuestas se muestran como texto, sin interpretar HTML. Si la IA falla, el MCP sigue funcionando.
- **Comprobación:** 81 pruebas simuladas y 4 contra la API real, correctas. En un navegador, con datos reales y una IA de imitación, la cuarta pregunta se rechazó. Con una clave falsa, NVIDIA respondió 403 y se mostró el aviso al administrador.

### 2026-12-22 · Fase 8: prueba con la IA real

- **Qué se hizo:** el autor hizo una pregunta en el chat con su clave de NVIDIA y funcionó.

### 2026-12-22 · Fase 9: MVC, preguntas sugeridas y los más vistos

- **Qué se hizo:** el código se separó en `models/`, `views/` y `controllers/`. La página sugiere 12 preguntas por tema y los 10 datasets más vistos de la semana, con una pregunta para cada uno.
- **Por qué:** quien llega por primera vez no sabe qué datos hay. Con MVC, cada cambio toca una sola capa.
- **Detalles:** si datos.gov.co falla, se conserva la última lista y se reintenta a los 5 minutos. Los totales sobre SECOP I, SECOP Integrado y SIMIT superan los 20 segundos de espera, así que para esos se sugiere una pregunta general. La política de seguridad de la página ya no permite código ni estilos incrustados.
- **Comprobación:** 90 pruebas simuladas y 5 contra la API real, correctas. En un navegador se cargaron los 10 más vistos y se envió una pregunta sugerida, con una IA de imitación.

### 2026-12-22 · Fase 10: proteger la clave de IA

- **Qué se hizo:** 3 preguntas al día por IP, 100 al día en total, 30 usos por minuto por IP y 30 peticiones por minuto a la IA entre todos.
- **Por qué:** una pregunta usa unas 4 peticiones a la IA, hasta 7. Limitar solo las preguntas no evita saturar la clave.
- **Contra bots:** se rechazan las preguntas que no vienen de la página, los fallos repetidos dejan de devolverse tras 6 intentos por IP y `robots.txt` excluye el chat y el MCP. Un bot avanzado con muchas IP aún puede agotar las 100 preguntas del día, pero no saturar la clave.
- **Comprobación:** 105 pruebas simuladas y 5 contra la API real, correctas. En una prueba, 50 IP preguntaron a la vez y la IA recibió 30 peticiones. Con NVIDIA y un navegador se probaron 6 preguntas sugeridas; las primeras 5 usaron 21 peticiones. Las cifras de hurtos, contratos, vehículos eléctricos y PM2.5 coincidieron con consultas directas.

### 2026-12-22 · Fases 11 y 12: despliegue y verificación

- **Qué se hizo:** sitio publicado en https://datos-colombia-mcp.onrender.com.
- **Comprobación:** la página, los más vistos, el chat con la IA real y el MCP responden. Una pregunta descontó el cupo. Cloudflare rechaza una `CF-Connecting-IP` inventada con un error 403, y `X-Forwarded-For` y `True-Client-IP` no renuevan el cupo.
