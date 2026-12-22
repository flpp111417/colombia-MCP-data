"""Límites de uso de la demo pública. Todo vive en memoria: no se guardan IP."""

import os
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from ipaddress import IPv6Address, ip_address, ip_network

# Desfase fijo: Colombia no cambia de hora y Windows no trae la base de zonas horarias.
BOGOTA = timezone(timedelta(hours=-5))
UNKNOWN_CLIENT = "unknown"


class LimitExceeded(Exception):
    """Límite alcanzado, con un mensaje apto para mostrar al usuario."""


def client_key(ip: str | None) -> str:
    """Identifica al cliente por su IP. Sin una IP válida, todos comparten un cupo."""
    try:
        address = ip_address((ip or "").strip())
    except ValueError:
        return UNKNOWN_CLIENT
    if isinstance(address, IPv6Address):
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)
        # Una sola conexión suele controlar todo el bloque /64.
        return str(ip_network((int(address), 64), strict=False))
    return str(address)


def _bogota_now() -> datetime:
    return datetime.now(BOGOTA)


class UsageLimiter:
    def __init__(
        self,
        daily_queries: int = 3,
        calls_per_minute: int = 30,
        daily_total: int = 500,
        now: Callable[[], datetime] = _bogota_now,
    ):
        if min(daily_queries, calls_per_minute, daily_total) < 1:
            raise ValueError("Los límites deben ser mayores que cero.")
        self._daily_queries = daily_queries
        self._calls_per_minute = calls_per_minute
        self._daily_total = daily_total
        self._now = now
        self._day = self._minute = ""
        self._queries: Counter[str] = Counter()
        self._calls: Counter[str] = Counter()

    @classmethod
    def from_env(cls) -> "UsageLimiter":
        return cls(
            daily_queries=int(os.environ.get("DEMO_DAILY_QUERIES", 3)),
            calls_per_minute=int(os.environ.get("DEMO_CALLS_PER_MINUTE", 30)),
            daily_total=int(os.environ.get("DEMO_DAILY_TOTAL", 500)),
        )

    def count_call(self, client: str) -> None:
        """Registra un uso de cualquier herramienta y frena las ráfagas."""
        self._discard_expired()
        if self._calls[client] >= self._calls_per_minute:
            raise LimitExceeded("Demasiadas peticiones seguidas. Espera un minuto.")
        self._calls[client] += 1

    @contextmanager
    def query_slot(self, client: str) -> Iterator[int]:
        """Gasta una consulta diaria y entrega las restantes. Si falla, la devuelve."""
        self._discard_expired()
        if self._queries[client] >= self._daily_queries:
            raise LimitExceeded(
                f"Agotaste las {self._daily_queries} consultas de hoy en la demo."
            )
        if self._queries.total() >= self._daily_total:
            raise LimitExceeded("La demo alcanzó su límite total de consultas de hoy.")
        # Se reserva antes de consultar para que las llamadas simultáneas no lo superen.
        self._queries[client] += 1
        day = self._day
        try:
            yield self._daily_queries - self._queries[client]
        except Exception:
            if day == self._day:
                self._queries[client] -= 1
            raise

    def _discard_expired(self) -> None:
        now = self._now()
        day, minute = f"{now:%Y-%m-%d}", f"{now:%Y-%m-%d %H:%M}"
        if day != self._day:
            self._day = day
            self._queries.clear()
        if minute != self._minute:
            self._minute = minute
            self._calls.clear()
