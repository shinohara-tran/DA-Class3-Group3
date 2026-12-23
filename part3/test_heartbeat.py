"""NIII-2: test nhip thoi gian. Chay: python -m pytest part3/test_heartbeat.py"""
import json
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import heartbeat  # noqa: E402


class FakeProducer:
    def __init__(self, full=0):
        self.sent, self.full = [], full

    def produce(self, topic, key, value):
        if self.full:
            self.full -= 1
            raise BufferError
        self.sent.append((topic, key.decode(), json.loads(value)))

    def poll(self, _):
        pass


def test_beats_every_symbol_then_stops():
    p = FakeProducer(full=1)  # nhip dau hang doi day: khong duoc lam chet luong
    stop = heartbeat.start(p, "crypto.trades", every=0.02)
    time.sleep(0.3)
    stop.set()
    time.sleep(0.05)
    n = len(p.sent)
    time.sleep(0.1)
    assert n == len(p.sent) and {s for _, s, _ in p.sent} == set(heartbeat.SYMBOLS)
    msg = p.sent[0][2]
    assert msg["event_type"] == "heartbeat" and msg["price"] is None
    datetime.strptime(msg["timestamp"], "%Y-%m-%dT%H:%M:%S.%fZ")  # dung dang Flink doc
