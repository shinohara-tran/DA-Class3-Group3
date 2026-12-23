"""Task III10: do do tre dau-cuoi va thong luong (ban tin/giay) cua luong crypto.trades -> Flink -> crypto.ohlcv,
crypto.alerts.

Script tu phat trade gia lap (buoc ngau nhien gia, timestamp = luc gui) vao crypto.trades theo tung muc toc do,
roi doc lai output Flink kem timestamp Kafka (thoi diem ban tin ra den Redpanda):
  - do tre nen    = luc nen den crypto.ohlcv - window_end (cuoi cua so, theo dong ho that)
  - do tre canh bao = luc canh bao den crypto.alerts - window_end cua nen gay canh bao
  - thong luong toi da: ban 1 loat N trade nhanh nhat co the, Flink xu ly xong sau bao lau.
Do tre da gom 2 giay cho watermark (cho tin tre) cua job III08.

Can chay truoc (xem part3/flink/docker-compose.yml): Redpanda, cum Flink, flink_ohlcv.py va flink_alerts.py.
Chay tren may host tu goc repo:  python part3/flink/measure_latency.py
Ket qua: report/bang_3_3_do_tre_thong_luong.csv
"""

import argparse
import json
import math
import os
import random
import statistics
import time
from datetime import datetime, timezone
from pathlib import Path

from confluent_kafka import Consumer, Producer

SYMBOLS = {"BTC/USD": 90000.0, "ETH/USD": 3000.0, "SOL/USD": 200.0, "LTC/USD": 90.0, "DOGE/USD": 0.2}
ROOT = Path(__file__).resolve().parents[2]


def iso_ms(t: float) -> str:
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def parse(ts: str) -> float:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp()


class Feed:
    def __init__(self, bootstrap: str):
        self.p = Producer({"bootstrap.servers": bootstrap, "linger.ms": 5, "queue.buffering.max.messages": 1_000_000})
        self.price = dict(SYMBOLS)
        self.n = 0

    def send(self, jump: float = 0.0, symbol: str | None = None) -> None:
        sym = symbol or random.choice(list(SYMBOLS))
        self.price[sym] *= math.exp(random.gauss(0, 1e-4) + jump)
        now = time.time()
        msg = {"event_type": "trade", "symbol": sym, "price": round(self.price[sym], 6),
               "size": round(random.uniform(0.01, 1), 6), "timestamp": iso_ms(now),
               "trade_id": f"bench-{self.n}", "taker_side": random.choice("BS"), "ingested_at": iso_ms(now)}
        while True:
            try:
                self.p.produce("crypto.trades", key=sym, value=json.dumps(msg))
                break
            except BufferError:
                self.p.poll(0.01)
        self.n += 1
        self.p.poll(0)

    def run(self, rate: float, seconds: float, spike_at: float | None = None) -> float:
        """Gui deu `rate` trade/giay trong `seconds` giay; tra ve toc do gui thuc te."""
        start, sent = time.time(), 0
        spiked = spike_at is None
        while (elapsed := time.time() - start) < seconds:
            if not spiked and elapsed >= spike_at:
                self.send(jump=0.02, symbol="ETH/USD")  # +2% dot ngot de job III09 phat canh bao
                sent, spiked = sent + 1, True
            while sent < rate * elapsed:
                self.send()
                sent += 1
            time.sleep(0.002)
        self.p.flush()
        return sent / (time.time() - start)


def read_all(bootstrap: str, topic: str, since: float, idle_s: float = 8) -> list[tuple[float, dict]]:
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": f"measure-{os.getpid()}-{topic}",
                  "auto.offset.reset": "earliest", "enable.auto.commit": False})
    c.subscribe([topic])
    out, started = [], time.time()
    last = started
    while time.time() - last < idle_s:
        m = c.poll(1.0)
        if m is None or m.error():
            continue
        arrived = m.timestamp()[1] / 1000
        if arrived > started:  # heartbeat den moi giay nen topic khong bao gio im: chi doc toi luc bat dau
            continue
        last = time.time()
        if arrived >= since:
            out.append((arrived, json.loads(m.value())))
    c.close()
    return out


def pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q * (len(xs) - 1))))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bootstrap", default=os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092"))
    ap.add_argument("--rates", default="10,100,1000,3000", help="Cac muc toc do (trade/giay)")
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--burst", type=int, default=200_000, help="So trade cho bai do thong luong toi da")
    args = ap.parse_args()
    random.seed(42)

    feed = Feed(args.bootstrap)
    t0 = time.time()
    phases = []
    feed.run(10, 25)  # khoi dong: du 20 nen 1s cho sigma cua III09 truoc khi do
    for rate in map(float, args.rates.split(",")):
        start = time.time()
        actual = feed.run(rate, args.seconds, spike_at=args.seconds / 2)
        phases.append((f"{rate:g}", start, time.time(), actual))
        print(f"Da gui muc {rate:g}/s: thuc te {actual:.0f}/s")

    burst_start = time.time()
    for _ in range(args.burst):
        feed.send()
    feed.p.flush()
    burst_sent_end = time.time()
    print(f"Da ban {args.burst} trade trong {burst_sent_end - burst_start:.1f}s")
    feed.run(10, 12)  # gui them de watermark vuot qua cua so cuoi cua loat ban

    print("Doc lai crypto.ohlcv va crypto.alerts ...")
    candles = read_all(args.bootstrap, "crypto.ohlcv", t0)
    alerts = read_all(args.bootstrap, "crypto.alerts", t0)

    rows = []
    for name, start, end, actual in phases:
        for win in ("1s", "5s", "1m"):
            sel = [(a, c) for a, c in candles
                   if c["window"] == win and start <= parse(c["window_start"]) and parse(c["window_end"]) <= end]
            if not sel:
                continue
            lat = [a - parse(c["window_end"]) for a, c in sel]
            got = sum(c["trade_count"] for _, c in sel)
            span = max(parse(c["window_end"]) for _, c in sel) - min(parse(c["window_start"]) for _, c in sel)
            rows.append({"Muc gui (trade/s)": name, "Toc do gui thuc te": round(actual), "Khung": win,
                         "So nen": len(sel), "Trade Flink dem duoc/giay": round(got / span),
                         "Do tre p50 (s)": round(statistics.median(lat), 2), "Do tre p95 (s)": round(pct(lat, 0.95), 2),
                         "Do tre max (s)": round(max(lat), 2)})
        al = [a - parse(x["timestamp"]) for a, x in alerts if start <= parse(x["timestamp"]) <= end + 1]
        if al:
            rows.append({"Muc gui (trade/s)": name, "Toc do gui thuc te": round(actual), "Khung": "canh bao",
                         "So nen": len(al), "Trade Flink dem duoc/giay": None,
                         "Do tre p50 (s)": round(statistics.median(al), 2), "Do tre p95 (s)": round(pct(al, 0.95), 2),
                         "Do tre max (s)": round(max(al), 2)})

    burst = [(a, c) for a, c in candles if c["window"] == "1s" and burst_start - 1 <= parse(c["window_start"])
             and parse(c["window_end"]) <= burst_sent_end + 1]
    done = max(a for a, _ in burst)
    counted = sum(c["trade_count"] for _, c in burst)
    assert counted >= args.burst, f"Flink dem {counted} < {args.burst} trade da ban"
    tput = args.burst / (done - burst_start)
    rows.append({"Muc gui (trade/s)": f"ban {args.burst}", "Toc do gui thuc te": round(args.burst / (burst_sent_end - burst_start)),
                 "Khung": "1s", "So nen": len(burst), "Trade Flink dem duoc/giay": round(tput),
                 "Do tre p50 (s)": None, "Do tre p95 (s)": None, "Do tre max (s)": round(done - burst_sent_end, 2)})

    import csv
    out = ROOT / "report" / "bang_3_3_do_tre_thong_luong.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(r)
    print(f"Thong luong toi da (gom ca thoi gian Python ban tin): {tput:.0f} trade/s | Da ghi {out}")


if __name__ == "__main__":
    main()
