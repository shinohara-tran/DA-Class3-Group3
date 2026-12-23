"""NIII-4: chay ca trang dashboard voi du lieu gia, khong can Redpanda. pytest -q part3/test_dashboard_app.py"""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import sys

from streamlit.testing.v1 import AppTest

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import dashboard_data as dd  # noqa: E402
from test_dashboard_data import bar  # noqa: E402

T0 = datetime(2026, 12, 11, 17, tzinfo=timezone.utc)


class FakeLive:
    """Thay LiveBars: 422 nen 1m thua va 2 tin cach nhau 15 gio, giong du lieu demo 11-12/12."""
    error = ""

    def __init__(self, brokers, store=None, topics=()):
        self.store = store or dd.BarStore()
        self.thread = type("T", (), {"is_alive": lambda self: True})()
        if store is None:
            for i in range(422):
                self.store.add(bar(T0 + timedelta(minutes=3 * i)))
        else:
            for i, hours in enumerate((5, 20)):
                self.store.add({"_topic": "news.sentiment", "published_at": (T0 + timedelta(hours=hours)).isoformat(),
                                "score": -0.5, "symbols": ["BTC/USD"], "news_id": str(i), "url": "https://a.vn/x",
                                "title": "t", "label": "negative"})

            self.store.add({"_topic": "crypto.alerts", "timestamp": (T0 + timedelta(hours=10)).isoformat(), "z_score": 4.2,
                            "symbol": "BTC/USD", "window": "1m", "price": 1, "threshold": 3})

    def close(self):
        pass


def test_overlay_view_reaches_oldest_news(monkeypatch):
    monkeypatch.setattr(dd, "LiveBars", FakeLive)
    at = AppTest.from_file(str(HERE / "dashboard.py"), default_timeout=60).run()
    assert not at.exception
    fig = json.loads(at.get("plotly_chart")[0].proto.spec)
    overlay = next(t for t in fig["data"] if t.get("name") == "FinBERT")
    left = fig["layout"]["xaxis"]["range"][0]
    assert len(overlay["x"]) == 2 and left <= min(overlay["x"])


def test_click_alert_moves_chart_and_click_coin_resets(monkeypatch):
    """U02: bam canh bao thi bieu do nhay toi dung luc do; doi coin thi bo diem dang xem."""
    monkeypatch.setattr(dd, "LiveBars", FakeLive)
    at = AppTest.from_file(str(HERE / "dashboard.py"), default_timeout=60).run()
    moment = T0 + timedelta(hours=10)
    at.button(key=f"cb_1m_{moment.timestamp():.0f}").click().run()
    left, right = json.loads(at.get("plotly_chart")[0].proto.spec)["layout"]["xaxis"]["range"]
    assert left < (moment + timedelta(hours=7)).replace(tzinfo=None).isoformat() < right
    at.button(key="chon_ETH").click().run()
    assert not at.exception and at.session_state["symbol"] == "ETH/USD" and at.session_state["focus"] is None


def test_15m_bars_merge_real_1m_bars(monkeypatch):
    """Nen 15 phut chi gop tu nen 1 phut: tong khoi luong giu nguyen, khong sinh nen o khoang trong."""
    monkeypatch.setattr(dd, "LiveBars", FakeLive)
    at = AppTest.from_file(str(HERE / "dashboard.py"), default_timeout=60).run()
    fig = json.loads(at.get("plotly_chart")[0].proto.spec)
    candles = next(t for t in fig["data"] if t["type"] == "candlestick")
    assert at.session_state["window"] == "15m" and len(candles["x"]) == 85  # 422 nen cach 3 phut = 1266 phut
    assert [t.split("KL ")[1] for t in candles["text"]][:2] == ["5,000000", "5,000000"]
