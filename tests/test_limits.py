from datetime import datetime, timedelta

import pytest

from datos_colombia_mcp.models.limits import BOGOTA, LimitExceeded, UsageLimiter, client_key


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 22, 23, 58, tzinfo=BOGOTA)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def use_question(limiter, client="a"):
    with limiter.question_slot(client):
        pass
    return limiter.remaining_questions(client)


def test_fourth_question_is_rejected_per_client(clock):
    limiter = UsageLimiter(now=clock)
    assert [use_question(limiter) for _ in range(3)] == [2, 1, 0]
    with pytest.raises(LimitExceeded, match="tus 3 preguntas"):
        use_question(limiter)
    assert use_question(limiter, "b") == 2


def test_quota_resets_at_midnight(clock):
    limiter = UsageLimiter(daily_questions=1, now=clock)
    use_question(limiter)
    clock.now += timedelta(minutes=1)
    with pytest.raises(LimitExceeded):
        use_question(limiter)
    clock.now += timedelta(minutes=1)
    assert use_question(limiter) == 0


def test_failed_question_is_refunded(clock):
    limiter = UsageLimiter(daily_questions=1, now=clock)
    with pytest.raises(RuntimeError), limiter.question_slot("a"):
        raise RuntimeError
    assert use_question(limiter) == 0


def test_failure_after_midnight_does_not_add_quota(clock):
    limiter = UsageLimiter(daily_questions=1, now=clock)
    with pytest.raises(RuntimeError), limiter.question_slot("a"):
        clock.now += timedelta(minutes=5)
        use_question(limiter)
        raise RuntimeError
    with pytest.raises(LimitExceeded):
        use_question(limiter)


def test_simultaneous_questions_do_not_exceed_quota(clock):
    limiter = UsageLimiter(daily_questions=1, now=clock)
    with limiter.question_slot("a"), pytest.raises(LimitExceeded):
        use_question(limiter)


def test_daily_total_covers_all_clients(clock):
    limiter = UsageLimiter(daily_total=2, now=clock)
    use_question(limiter, "a")
    assert use_question(limiter, "b") == 0
    with pytest.raises(LimitExceeded, match="máximo de preguntas"):
        use_question(limiter, "c")


def test_failed_attempts_are_limited(clock):
    limiter = UsageLimiter(daily_questions=1, now=clock)
    for _ in range(2):
        with pytest.raises(RuntimeError), limiter.question_slot("a"):
            raise RuntimeError
    with pytest.raises(LimitExceeded, match="intentos fallidos"):
        use_question(limiter)
    assert use_question(limiter, "b") == 0


def test_ai_calls_use_a_sliding_minute(clock):
    limiter = UsageLimiter(ai_calls_per_minute=2, now=clock)
    limiter.count_ai_call()
    clock.now += timedelta(seconds=50)
    limiter.count_ai_call()
    clock.now += timedelta(seconds=9)
    with pytest.raises(LimitExceeded):
        limiter.count_ai_call()
    clock.now += timedelta(seconds=1)
    limiter.count_ai_call()
    with pytest.raises(LimitExceeded):
        limiter.count_ai_call()


def test_calls_per_minute(clock):
    limiter = UsageLimiter(calls_per_minute=2, now=clock)
    limiter.count_call("a")
    limiter.count_call("a")
    with pytest.raises(LimitExceeded, match="Espera un minuto"):
        limiter.count_call("a")
    limiter.count_call("b")
    clock.now += timedelta(minutes=1)
    limiter.count_call("a")


@pytest.mark.parametrize(
    ("ip", "expected"),
    [
        ("203.0.113.7", "203.0.113.7"),
        ("::ffff:203.0.113.7", "203.0.113.7"),
        ("2001:db8:1:2:aaaa::1", "2001:db8:1:2::/64"),
        ("2001:db8:1:2:bbbb::9", "2001:db8:1:2::/64"),
        ("no-es-una-ip", "unknown"),
        ("", "unknown"),
        (None, "unknown"),
    ],
)
def test_client_key(ip, expected):
    assert client_key(ip) == expected


def test_configuration_from_environment(monkeypatch):
    monkeypatch.setenv("CHAT_DAILY_QUESTIONS", "1")
    assert use_question(UsageLimiter.from_env()) == 0


def test_rejects_non_positive_limits():
    with pytest.raises(ValueError, match="mayores que cero"):
        UsageLimiter(daily_questions=0)
