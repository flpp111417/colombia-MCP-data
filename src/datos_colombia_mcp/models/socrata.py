"""Cliente de solo lectura para datos.gov.co (plataforma Socrata)."""

import asyncio
import re
from datetime import UTC, date, datetime
from typing import Any

import httpx

HOST = "www.datos.gov.co"
BASE_URL = f"https://{HOST}"
TRM_DATASET_ID = "32sa-8pi3"
MAX_ROWS = 100
MAX_DESCRIPTION = 300

_VALID_ID = re.compile(r"[a-z0-9]{4}-[a-z0-9]{4}")
_COUNTS_ROWS = re.compile(r"count\(\s*\*\s*\)", re.IGNORECASE)
_QUANTITY = re.compile(r"cantidad|cant_|(total|numero|n_mero)_?(de_)?casos")
_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}


class SocrataError(Exception):
    """Error con un mensaje apto para mostrar al usuario."""


def validate_id(dataset_id: str) -> str:
    # El id forma parte de la URL: validarlo impide consultar otras rutas.
    if not _VALID_ID.fullmatch(dataset_id):
        raise SocrataError(
            f"Id de dataset inválido: {dataset_id!r}. Debe tener la forma 'abcd-1234'."
        )
    return dataset_id


def _validate_limit(limit: int) -> int:
    if not 1 <= limit <= MAX_ROWS:
        raise SocrataError(f"El límite debe estar entre 1 y {MAX_ROWS}.")
    return limit


def _truncate(text: str | None) -> str:
    text = " ".join((text or "").split())
    if len(text) <= MAX_DESCRIPTION:
        return text
    return text[: MAX_DESCRIPTION - 1] + "…"


def _unix_date(seconds: int | None) -> str | None:
    if seconds is None:
        return None
    return datetime.fromtimestamp(seconds, UTC).date().isoformat()


def _summary(resource: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": resource["id"],
        "name": resource["name"],
        "publisher": resource.get("attribution"),
        "description": _truncate(resource.get("description")),
        "data_updated_at": (resource.get("data_updated_at") or "")[:10] or None,
    }


class SocrataClient:
    def __init__(self, app_token: str | None = None, retry_delay: float = 1.0):
        self._retry_delay = retry_delay
        self._http = httpx.AsyncClient(
            base_url=BASE_URL,
            timeout=20.0,
            headers={"X-App-Token": app_token} if app_token else {},
        )

    async def __aenter__(self) -> "SocrataClient":
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()

    async def close(self) -> None:
        await self._http.aclose()

    async def search(self, text: str, limit: int = 10) -> list[dict[str, Any]]:
        """Busca datasets en el catálogo."""
        return [_summary(r) for r in await self._catalog(limit, q=text)]

    async def most_viewed(self, limit: int = 10) -> list[dict[str, Any]]:
        """Devuelve los datasets con más visitas en la última semana."""
        resources = await self._catalog(limit, order="page_views_last_week")
        return [
            {
                **_summary(r),
                "weekly_views": (r.get("page_views") or {}).get("page_views_last_week", 0),
            }
            for r in resources
        ]

    async def _catalog(self, limit: int, **params: str) -> list[dict[str, Any]]:
        data = await self._get(
            "/api/catalog/v1",
            {
                "domains": HOST,
                "search_context": HOST,
                "only": "dataset",
                "limit": _validate_limit(limit),
                **params,
            },
        )
        return [r["resource"] for r in data["results"]]

    async def describe(self, dataset_id: str) -> dict[str, Any]:
        """Devuelve las columnas y los metadatos de un dataset."""
        d = await self._get(f"/api/views/{validate_id(dataset_id)}.json")
        return {
            "id": dataset_id,
            "name": d.get("name"),
            "publisher": d.get("attribution"),
            "description": _truncate(d.get("description")),
            "license": (d.get("license") or {}).get("name"),
            "data_updated_at": _unix_date(d.get("rowsUpdatedAt")),
            "columns": [
                {
                    "field": c["fieldName"],
                    "name": c.get("name"),
                    "type": c["dataTypeName"],
                }
                for c in d.get("columns", [])
            ],
        }

    async def query(
        self,
        dataset_id: str,
        *,
        select: str | None = None,
        where: str | None = None,
        order: str | None = None,
        group: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """Consulta filas de un dataset con cláusulas SoQL."""
        params: dict[str, Any] = {"$limit": _validate_limit(limit)}
        clauses = {"$select": select, "$where": where, "$order": order, "$group": group}
        params.update({k: v for k, v in clauses.items() if v})
        return await self._get(f"/resource/{validate_id(dataset_id)}.json", params)

    async def query_warnings(
        self, dataset_id: str, *, select: str | None, order: str | None, truncated: bool
    ) -> list[str]:
        """Señala lecturas engañosas de un resultado, para que el LLM pueda corregirlas."""
        warnings = []
        if truncated and not order:
            warnings.append(
                "Resultado recortado y sin orden: puede omitir lo más reciente o lo mayor. "
                "Repite la consulta con order, p. ej. por fecha o año DESC."
            )
        if select and _COUNTS_ROWS.search(select):
            try:
                columns = (await self.describe(dataset_id))["columns"]
            except SocrataError:
                return warnings  # El aviso es una ayuda: su fallo no invalida los datos.
            for column in columns:
                if column["type"] == "number" and _QUANTITY.match(column["field"]):
                    field = column["field"]
                    warnings.append(
                        f"count(*) cuenta filas, no casos. Si '{field}' dice cuántos casos "
                        f"agrupa cada fila, la cifra correcta es sum({field}): repite la "
                        "consulta."
                    )
        return warnings

    async def trm(self, on_date: date | None = None) -> dict[str, Any]:
        """Devuelve la TRM vigente en una fecha, o la más reciente publicada."""
        where = None
        if on_date:
            # Cada fila cubre un rango: la del sábado vale también domingo y festivos.
            day = f"'{on_date.isoformat()}T00:00:00'"
            where = f"vigenciadesde <= {day} AND vigenciahasta >= {day}"
        rows = await self.query(
            TRM_DATASET_ID, where=where, order="vigenciadesde DESC", limit=1
        )
        if not rows:
            raise SocrataError(f"No hay TRM publicada para {on_date or 'ninguna fecha'}.")
        row = rows[0]
        return {
            "value": float(row["valor"]),
            "unit": "COP por USD",
            "valid_from": row["vigenciadesde"][:10],
            "valid_to": row["vigenciahasta"][:10],
        }

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        for last_attempt in (False, True):
            try:
                r = await self._http.get(path, params=params)
            except httpx.TransportError as e:
                if last_attempt:
                    raise SocrataError("No fue posible conectar con datos.gov.co.") from e
            else:
                if r.is_success:
                    try:
                        return r.json()
                    except ValueError as e:
                        raise SocrataError("datos.gov.co no devolvió JSON.") from e
                if last_attempt or r.status_code not in _TRANSIENT_STATUSES:
                    raise SocrataError(_error_message(r))
            await asyncio.sleep(self._retry_delay)
        raise AssertionError("inalcanzable")


def _error_message(r: httpx.Response) -> str:
    if r.status_code == 429:
        return "datos.gov.co recibió demasiadas consultas. Intenta más tarde."
    try:
        detail = r.json()["message"]
    except (ValueError, KeyError, TypeError):
        detail = "sin detalle"
    return f"datos.gov.co respondió {r.status_code}: {detail}"
