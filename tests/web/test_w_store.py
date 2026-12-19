"""Task 1: settings, the conversation store, the daily counters and the spending estimate."""

import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from w_helpers import AVION, TODAY, session_for

from ccva.web.settings import Settings, toronto_today
from ccva.web.store import (
    Conversation,
    DailyCounter,
    DailySpend,
    Store,
    VisitorCounter,
    cost_usd,
    log_end,
)


def test_settings_defaults_and_env():
    s = Settings.from_env({})
    assert (s.daily_conversation_limit, s.daily_spend_limit_usd, s.conversations_per_visitor) == (
        100,
        Decimal(10),
        5,
    )
    assert (s.messages_per_conversation, s.message_max_chars) == (20, 500)
    assert (s.min_seconds_between_messages, s.conversation_idle_minutes) == (2, 30)
    assert not s.api_key_present
    s = Settings.from_env({"DAILY_SPEND_LIMIT_USD": "2.5", "ANTHROPIC_API_KEY": "sk-x"})
    assert s.daily_spend_limit_usd == Decimal("2.5") and s.api_key_present
    assert not Settings.from_env({"ANTHROPIC_API_KEY": "  "}).api_key_present
    assert "sk-x" not in repr(Settings.from_env({"ANTHROPIC_API_KEY": "sk-x"}))


def test_cost_usd_hand_checked():
    # 1,000 in x $4 + 2,000 out x $20 + 10,000 cache read x $0.20 + 4,000 cache write x $5
    # per million = 0.004 + 0.04 + 0.002 + 0.02 = $0.066
    t = {
        "input_tokens": 1000,
        "output_tokens": 2000,
        "cache_read_input_tokens": 10000,
        "cache_creation_input_tokens": 4000,
    }
    assert cost_usd(t) == Decimal("0.066")


def test_daily_counter_resets_on_new_toronto_day():
    c = DailyCounter(100)
    assert all(c.try_start(date(2026, 12, 16)) for _ in range(100))
    assert not c.try_start(date(2026, 12, 16))
    assert c.try_start(date(2026, 12, 17))


def test_visitor_counter_is_per_visitor():
    v = VisitorCounter(5)
    assert all(v.try_start(TODAY, "1.1.1.1") for _ in range(5))
    assert not v.try_start(TODAY, "1.1.1.1")
    assert v.try_start(TODAY, "2.2.2.2")
    assert v.try_start(TODAY + timedelta(days=1), "1.1.1.1")


def test_daily_spend_limit():
    s = DailySpend(Decimal(10))
    s.add(TODAY, Decimal("9.99"))
    assert not s.over(TODAY)
    s.add(TODAY, Decimal("0.01"))
    assert s.over(TODAY) and s.total(TODAY) == Decimal(10)
    assert not s.over(TODAY + timedelta(days=1))
    assert s.total(TODAY + timedelta(days=1)) == 0


def test_toronto_today_uses_toronto_date():
    # 2026-12-17 03:00 UTC is still 2026-12-16 in Toronto (UTC-5 in winter)
    assert toronto_today(datetime(2026, 12, 17, 3, 0, tzinfo=UTC)) == date(2026, 12, 16)
    assert toronto_today(datetime(2026, 12, 17, 6, 0, tzinfo=UTC)) == date(2026, 12, 17)


def _conv(now: float) -> Conversation:
    return Conversation(session=session_for(AVION), last_used_at=now)


def test_store_sweep_skips_busy_and_recent():
    store = Store(idle_minutes=30)
    idle = store.add(_conv(0))
    busy_conv = _conv(0)
    busy_conv.busy = True
    busy = store.add(busy_conv)
    recent = store.add(_conv(25 * 60))
    removed = store.sweep(now=31 * 60)
    assert [c.last_used_at for c in removed] == [0] and len(removed) == 1
    assert store.get(idle, now=31 * 60) is None
    assert store.get(busy, now=31 * 60) is busy_conv
    assert store.get(recent, now=31 * 60) is not None


def test_store_get_updates_last_used_and_remove():
    store = Store(idle_minutes=30)
    cid = store.add(_conv(0))
    store.get(cid, now=20 * 60)
    assert store.sweep(now=40 * 60) == []  # used at 20 min, idle only 20 min
    assert store.remove(cid) is not None and store.remove(cid) is None


def test_store_ids_are_unguessable():
    store = Store(idle_minutes=30)
    a, b = store.add(_conv(0)), store.add(_conv(0))
    assert a != b and len(a) >= 40 and len(b) >= 40


def test_log_end_has_counts_not_text(caplog):
    conv = _conv(0)
    conv.session.messages.append({"role": "user", "content": "my secret answer"})
    conv.messages_sent = 3
    conv.session.tokens["output_tokens"] = 1234
    with caplog.at_level(logging.INFO, logger="ccva.web"):
        log_end(conv, "ended")
    assert AVION in caplog.text and "1234" in caplog.text and "ended" in caplog.text
    assert "my secret answer" not in caplog.text


def test_card_request_settings(caplog):
    s = Settings.from_env({})
    assert (s.card_requests_per_visitor, s.card_requests_per_day) == (3, 50)
    assert not s.card_requests_ready
    s = Settings.from_env({"CARD_REQUESTS_REPO": "me/reqs", "CARD_REQUESTS_TOKEN": "tok-x"})
    assert s.card_requests_ready and s.card_requests_repo == "me/reqs"
    assert "tok-x" not in repr(s)
    assert not Settings.from_env({"CARD_REQUESTS_REPO": "me/reqs"}).card_requests_ready
    for bad in ("me", "me/reqs/x", "https://github.com/me/reqs", "me/.."):
        s = Settings.from_env({"CARD_REQUESTS_REPO": bad, "CARD_REQUESTS_TOKEN": "t"})
        assert s.card_requests_repo == "" and not s.card_requests_ready
    assert "not in owner/name form" in caplog.text


def test_counters_give_back_a_reserved_place():
    daily, visitors = DailyCounter(1), VisitorCounter(1)
    assert daily.try_start(TODAY) and not daily.try_start(TODAY)
    daily.release(TODAY)
    assert daily.try_start(TODAY)
    assert visitors.try_start(TODAY, "a") and not visitors.try_start(TODAY, "a")
    visitors.release(TODAY, "a")
    assert visitors.try_start(TODAY, "a")
    # a release never goes below zero, and a release from yesterday changes nothing
    fresh = DailyCounter(1)
    fresh.release(TODAY)
    assert fresh.try_start(TODAY) and not fresh.try_start(TODAY)
    visitors.release(TODAY - timedelta(days=1), "a")
    assert not visitors.try_start(TODAY, "a")
