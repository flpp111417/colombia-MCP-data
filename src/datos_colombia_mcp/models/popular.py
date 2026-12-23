"""Los datasets más vistos de datos.gov.co, con una pregunta sugerida para cada uno."""

import asyncio
from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

from .limits import bogota_now
from .socrata import SocrataClient, SocrataError

COUNT = 10
RETRY_AFTER = timedelta(minutes=5)
MAX_NAME = 150

# Preguntas comprobadas con los datos reales. Los demás datasets usan una general, que
# también conviene a los más grandes: sumar todas sus filas supera el tiempo de espera.
QUESTIONS = {
    "jbjy-vk9h": "¿Cuáles son los contratos de mayor valor firmados este mes en SECOP II?",
    "p6dx-8zbt": "¿Qué departamentos publicaron más procesos en SECOP II este mes?",
    "i3kx-3zps": "¿Cuáles fueron los últimos premios mayores de las loterías publicados?",
    "32sa-8pi3": "¿Cómo ha cambiado la TRM en los últimos 10 días?",
    "i7cb-raxc": "¿Cuántos medicamentos vigentes tienen acetaminofén?",
    "c82u-588k": "¿Qué cámaras de comercio tienen más matrículas activas?",
    "c36g-9fc2": "¿Qué departamentos tienen más sedes de servicios de salud?",
    "4w3i-wxax": "¿Cuál fue el último premio mayor publicado de la Lotería de Medellín?",
    "qmzu-gj57": "¿Qué departamentos tienen más proveedores registrados en SECOP II?",
    "3qxn-uc22": "¿Qué entidades tienen más personas expuestas políticamente?",
    "epfm-5fhb": "¿Qué tipos de actores del RUNT hay y cuántos registros tiene cada uno?",
}


def _question_for(dataset: dict[str, Any]) -> str:
    general = (
        f"¿Qué información tiene el dataset «{dataset['name'][:MAX_NAME]}» "
        f"({dataset['id']}) y de cuándo son sus datos?"
    )
    return QUESTIONS.get(dataset["id"], general)


class PopularDatasets:
    """Guarda la lista en memoria y la renueva una vez al día, con la primera visita."""

    def __init__(
        self, app_token: str | None = None, now: Callable[[], datetime] = bogota_now
    ):
        self._app_token = app_token
        self._now = now
        self._lock = asyncio.Lock()
        self._datasets: list[dict[str, Any]] = []
        self._updated_on = ""
        self._retry_at: datetime | None = None

    async def today(self) -> dict[str, Any]:
        """Devuelve la lista de hoy o, si datos.gov.co falla, la última disponible."""
        async with self._lock:
            now = self._now()
            today = now.date().isoformat()
            can_try = self._retry_at is None or now >= self._retry_at
            if self._updated_on != today and can_try:
                try:
                    async with SocrataClient(app_token=self._app_token) as client:
                        datasets = await client.most_viewed(COUNT)
                except SocrataError:
                    # Sin esta espera, cada visita repetiría una consulta que está fallando.
                    self._retry_at = now + RETRY_AFTER
                else:
                    self._datasets = [{**d, "question": _question_for(d)} for d in datasets]
                    self._updated_on = today
                    self._retry_at = None
        if not self._datasets:
            raise SocrataError("La lista de los más vistos no está disponible por ahora.")
        return {"updated_on": self._updated_on, "datasets": self._datasets}
