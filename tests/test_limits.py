from datetime import datetime, timedelta

import pytest

from datos_colombia_mcp.limits import BOGOTA, LimitExceeded, UsageLimiter, client_key


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 22, 23, 58, tzinfo=BOGOTA)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


def use_query(limiter, client="a"):
    with limiter.query_slot(client) as remaining:
        return remaining


def test_fourth_query_is_rejected_per_client(clock):
    limiter = UsageLimiter(now=clock)
    assert [use_query(limiter) for _ in range(3)] == [2, 1, 0]
    with pytest.raises(LimitExceeded, match="las 3 consultas"):
        use_query(limiter)
    assert use_query(limiter, "b") == 2


def test_quota_resets_at_midnight(clock):
    limiter = UsageLimiter(daily_queries=1, now=clock)
    use_query(limiter)
    clock.now += timedelta(minutes=1)
    with pytest.raises(LimitExceeded):
        use_query(limiter)
    clock.now += timedelta(minutes=1)
    assert use_query(limiter) == 0


def test_failed_query_is_refunded(clock):
    limiter = UsageLimiter(daily_queries=1, now=clock)
    with pytest.raises(RuntimeError), limiter.query_slot("a"):
        raise RuntimeError
    assert use_query(limiter) == 0


def test_failure_after_midnight_does_not_add_quota(clock):
    limiter = UsageLimiter(daily_queries=1, now=clock)
    with pytest.raises(RuntimeError), limiter.query_slot("a"):
        clock.now += timedelta(minutes=5)
        use_query(limiter)
        raise RuntimeError
    with pytest.raises(LimitExceeded):
        use_query(limiter)


def test_simultaneous_queries_do_not_exceed_quota(clock):
    limiter = UsageLimiter(daily_queries=1, now=clock)
    with limiter.query_slot("a"), pytest.raises(LimitExceeded):
        use_query(limiter)


def test_daily_total_covers_all_clients(clock):
    limiter = UsageLimiter(daily_total=2, now=clock)
    use_query(limiter, "a")
    use_query(limiter, "b")
    with pytest.raises(LimitExceeded, match="límite total"):
        use_query(limiter, "c")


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


def test_configuration_from_environment(monkeypatch, clock):
    monkeypatch.setenv("DEMO_DAILY_QUERIES", "1")
    limiter = UsageLimiter.from_env()
    assert use_query(limiter) == 0


def test_rejects_non_positive_limits():
    with pytest.raises(ValueError, match="mayores que cero"):
        UsageLimiter(daily_queries=0)
