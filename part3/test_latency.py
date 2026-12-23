"""NIII-2: test độ trễ p50/p95 của nến. Chạy: python -m pytest part3/test_latency.py"""
from datetime import datetime, timedelta, timezone
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from dashboard_data import BarStore, LATENCY_BARS  # noqa: E402
from latency_report import lost  # noqa: E402

START = datetime(2026, 12, 22, 14, 0, tzinfo=timezone.utc)


def add(store, i, late, symbol='BTC/USD'):
    start = START + timedelta(seconds=i)
    end = start + timedelta(seconds=1)
    bar = dict(symbol=symbol, window='1s', window_start=start.isoformat(), window_end=end.isoformat(),
               processed_at=end.isoformat(), open=1.0, high=1.0, low=1.0, close=1.0, vwap=1.0, volume=1.0, trade_count=1)
    assert store.add(bar, end.timestamp() + late)


def test_percentiles_and_window_of_recent_bars():
    store = BarStore()
    for i in range(100):  # 50 nến đầu trễ 60 s, 50 nến sau trễ 1..50 s
        add(store, i * 65, 60 if i < 50 else i - 49)
    late = store.latency('1s')
    assert late['n'] == LATENCY_BARS and (late['p50'], late['p95'], late['max']) == (25, 48, 50)


def test_order_of_partitions_does_not_matter():
    store = BarStore()
    for i in reversed(range(100)):  # nến mới đọc trước nến cũ, như khi đọc nhiều partition từ đầu
        add(store, i * 65, 60 if i < 50 else 2)
    assert store.latency('1s')['p95'] == 2


def test_reemitted_bar_is_not_late():
    store = BarStore()
    add(store, 0, 2)
    add(store, 0, 600)
    assert store.latency('1s')['max'] == 2


def test_replay_clock_is_not_reported_as_latency():
    for late in (-300, 7 * 86400):  # x10 --shift-time đi trước đồng hồ; replay giữ giờ cũ
        store = BarStore()
        for i in range(10):
            add(store, i, late)
        assert store.latency('1s') == {'n': 0, 'simulated': True}
    assert BarStore().latency('1m') == {'n': 0, 'simulated': False}


def test_job_restart_does_not_hide_real_measurements():
    store = BarStore()
    for i in range(400):  # job chạy lại, phát lại nến cũ 5 ngày
        add(store, i, 5 * 86400)
    add(store, 6 * 86400, 2)  # rồi có một nến thật
    assert store.latency('1s')['p95'] == 2
    add(store, 7 * 86400, 3)  # lần chạy hôm sau không trộn với hôm trước
    late = store.latency('1s')
    assert (late['n'], late['p95']) == (1, 3)


def test_lost_counts_only_real_trades_missing_from_1s_bars():
    def msg(kind, ts):
        return {'event_type': kind, 'symbol': 'BTC/USD', 'timestamp': f'2026-12-22T14:00:{ts}Z'}
    sent = [msg('trade', '01.200'), msg('trade', '01.900'), msg('trade', '05.000'), msg('trade', '18.000'), msg('heartbeat', '20.000')]
    bar = {'symbol': 'BTC/USD', 'window': '1s', 'window_start': '2026-12-22T14:00:01Z', 'trade_count': 1}
    total, missing = lost(sent, [bar, {**bar, 'window': '5s', 'trade_count': 3}])
    assert total == 3 and sorted(missing.values()) == [1, 1]
