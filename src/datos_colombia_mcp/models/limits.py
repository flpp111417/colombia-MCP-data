"""Límites de uso del servidor público. Todo vive en memoria: no se guardan IP."""

import os
from collections import Counter, deque
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from ipaddress import IPv6Address, ip_address, ip_network

# Desfase fijo: Colombia no cambia de hora y Windows no trae la base de zonas horarias.
BOGOTA = timezone(timedelta(hours=-5))
UNKNOWN_CLIENT = "unknown"
MINUTE = timedelta(minutes=1)
# Intentos permitidos por cada pregunta del cupo, contando los que fallan.
ATTEMPTS_PER_QUESTION = 2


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


def request_client(headers: Mapping[str, str]) -> str:
    """Identifica al cliente de una petición HTTP."""
    # Cloudflare, delante de Render, escribe esta cabecera. X-Forwarded-For no sirve:
    # puede conservar un valor inventado por el cliente.
    return client_key(headers.get("cf-connecting-ip"))


def bogota_now() -> datetime:
    return datetime.now(BOGOTA)


class UsageLimiter:
    """Frena ráfagas, reparte las preguntas diarias del chat y protege la clave de IA.

    El MCP no tiene límite diario: cada persona paga su propia IA.
    """

    def __init__(
        self,
        daily_questions: int = 3,
        daily_total: int = 100,
        calls_per_minute: int = 30,
        ai_calls_per_minute: int = 30,
        now: Callable[[], datetime] = bogota_now,
    ):
        if min(daily_questions, daily_total, calls_per_minute, ai_calls_per_minute) < 1:
            raise ValueError("Los límites deben ser mayores que cero.")
        self._daily_questions = daily_questions
        self._daily_total = daily_total
        self._calls_per_minute = calls_per_minute
        self._ai_calls_per_minute = ai_calls_per_minute
        self._now = now
        self._day = self._minute = ""
        self._questions: Counter[str] = Counter()
        self._attempts: Counter[str] = Counter()
        self._calls: Counter[str] = Counter()
        self._ai_calls: deque[datetime] = deque()

    @classmethod
    def from_env(cls) -> "UsageLimiter":
        return cls(
            daily_questions=int(os.environ.get("CHAT_DAILY_QUESTIONS", 3)),
            daily_total=int(os.environ.get("CHAT_DAILY_TOTAL", 100)),
            calls_per_minute=int(os.environ.get("CALLS_PER_MINUTE", 30)),
            ai_calls_per_minute=int(os.environ.get("LLM_CALLS_PER_MINUTE", 30)),
        )

    def count_call(self, client: str) -> None:
        """Registra un uso de una herramienta o del chat y frena las ráfagas."""
        self._discard_expired()
        if self._calls[client] >= self._calls_per_minute:
            raise LimitExceeded("Demasiadas peticiones seguidas. Espera un minuto.")
        self._calls[client] += 1

    def count_ai_call(self) -> None:
        """Registra una petición a la IA, entre todos los visitantes.

        Una pregunta usa varias. Se mide el último minuto exacto, no el del reloj: así
        no caben dos ráfagas seguidas al cambiar de minuto.
        """
        now = self._now()
        while self._ai_calls and now - self._ai_calls[0] >= MINUTE:
            self._ai_calls.popleft()
        if len(self._ai_calls) >= self._ai_calls_per_minute:
            raise LimitExceeded("La IA recibió demasiadas peticiones. Espera un minuto.")
        self._ai_calls.append(now)

    def remaining_questions(self, client: str) -> int:
        self._discard_expired()
        return min(
            self._daily_questions - self._questions[client],
            self._daily_total - self._questions.total(),
        )

    @contextmanager
    def question_slot(self, client: str) -> Iterator[None]:
        """Gasta una pregunta del chat. Si la respuesta falla, la devuelve."""
        self._discard_expired()
        if self._questions[client] >= self._daily_questions:
            raise LimitExceeded(
                f"Ya usaste tus {self._daily_questions} preguntas de hoy. "
                "Vuelve mañana o conecta el MCP a tu propia IA."
            )
        if self._questions.total() >= self._daily_total:
            raise LimitExceeded(
                "El chat alcanzó su máximo de preguntas de hoy. "
                "Vuelve mañana o conecta el MCP a tu propia IA."
            )
        # Las preguntas fallidas se devuelven, pero también gastan IA: sin este tope, un bot
        # podría provocar fallos sin fin.
        if (
            self._attempts[client] >= self._daily_questions * ATTEMPTS_PER_QUESTION
            or self._attempts.total() >= self._daily_total * ATTEMPTS_PER_QUESTION
        ):
            raise LimitExceeded("Hubo demasiados intentos fallidos hoy. Vuelve mañana.")
        self._attempts[client] += 1
        # Se reserva antes de preguntar para que las llamadas simultáneas no lo superen.
        self._questions[client] += 1
        day = self._day
        try:
            yield
        except Exception:
            if day == self._day:
                self._questions[client] -= 1
            raise

    def _discard_expired(self) -> None:
        now = self._now()
        day, minute = f"{now:%Y-%m-%d}", f"{now:%Y-%m-%d %H:%M}"
        if day != self._day:
            self._day = day
            self._questions.clear()
            self._attempts.clear()
        if minute != self._minute:
            self._minute = minute
            self._calls.clear()
