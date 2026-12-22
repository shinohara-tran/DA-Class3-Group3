"""NIII-4: nen 1m giu 24 gio de overlay sentiment co tin. pytest -q part3/test_dashboard_data.py"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import dashboard_data as dd  # noqa: E402


def bar(t, window="1m"):
    end = t + timedelta(seconds=dd.WINDOWS[window])
    return {"symbol": "BTC/USD", "window": window, "window_start": t.isoformat(), "window_end": end.isoformat(),
            "processed_at": end.isoformat(), "open": 1, "high": 1, "low": 1, "close": 1, "volume": 1, "vwap": 1,
            "trade_count": 1}


def test_1m_keeps_24h_and_news_from_20h_ago_is_plotted():
    store = dd.BarStore()
    t0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
    for i in range(1500):
        store.add(bar(t0 + timedelta(minutes=i)))
    rows, _, _ = store.snapshot("BTC/USD", "1m")
    assert len(rows) == 1440
    news = [{"at": t0 + timedelta(minutes=1500 - 20 * 60)}]
    assert len(list(dd.sentiment_points(news, rows))) == 1
    small = dd.BarStore({"1s": 300, "5s": 720, "1m": 300})  # gioi han cu: tin 20 gio truoc bi mat
    for i in range(1500):
        small.add(bar(t0 + timedelta(minutes=i)))
    assert list(dd.sentiment_points(news, small.snapshot("BTC/USD", "1m")[0])) == []
