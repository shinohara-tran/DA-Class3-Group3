"""Task III08: doi chieu nen OHLCV do Flink ghi vao crypto.ohlcv voi ban tinh doc lap bang Python.

Ban tinh doc lap (oracle) doc lai dung file JSONL da replay vao crypto.trades, tu gom nen 1s/5s/1m,
roi so tung nen voi output cua Flink. Them mot phep so tham khao: nen 1m cua Flink voi bar_1m cua Alpaca.

Cach chay (tren may host, sau khi replay xong va job flink_ohlcv.py da chay):
    python part3/flink/check_ohlcv.py --trades data/recordings/trades_1h.jsonl
Thoat ma 1 neu co nen lech.
"""

import argparse
import json
import math
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from confluent_kafka import Consumer

SIZES = {"1s": 1, "5s": 5, "1m": 60}
FIELDS = ("open", "high", "low", "close", "volume", "trade_count", "vwap")


def parse_utc(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)


def fmt_s(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def oracle(events: list[dict]) -> dict:
    """Nen theo (symbol, window, window_start); open/close = lenh som/muon nhat theo timestamp."""
    groups = defaultdict(list)
    for i, e in enumerate(events):
        if e["event_type"] != "trade":
            continue
        t = parse_utc(e["timestamp"])
        for name, sec in SIZES.items():
            start = datetime.fromtimestamp(int(t.timestamp()) // sec * sec, timezone.utc)
            groups[(e["symbol"], name, fmt_s(start))].append((t, i, e["price"], e["size"]))
    out = {}
    for key, rows in groups.items():
        rows.sort()  # theo thoi gian, cung thoi gian thi theo thu tu trong file
        vol = sum(r[3] for r in rows)
        out[key] = {
            "open": rows[0][2], "high": max(r[2] for r in rows), "low": min(r[2] for r in rows),
            "close": rows[-1][2], "volume": vol, "trade_count": len(rows),
            "vwap": sum(r[2] * r[3] for r in rows) / vol if vol else None,
        }
    return out


def read_topic(bootstrap: str, idle_s: float, topic: str = "crypto.ohlcv") -> list[dict]:
    c = Consumer({"bootstrap.servers": bootstrap, "group.id": f"check-ohlcv-{os.getpid()}",
                  "auto.offset.reset": "earliest", "enable.auto.commit": False})
    c.subscribe([topic])
    rows, idle = [], 0.0
    while idle < idle_s:
        msg = c.poll(1.0)
        if msg is None or msg.error():
            idle += 1.0
            continue
        idle = 0.0
        rows.append(json.loads(msg.value()))
    c.close()
    return rows


def close_enough(a, b) -> bool:
    if a is None or b is None:
        return a is b
    return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-12)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trades", required=True, help="File JSONL da replay vao crypto.trades")
    ap.add_argument("--bootstrap", default=os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092"))
    ap.add_argument("--idle", type=float, default=10, help="Dung doc topic sau N giay khong co tin moi")
    args = ap.parse_args()

    with open(args.trades, encoding="utf-8") as f:
        events = [json.loads(line) for line in f if line.strip()]
    expected = oracle(events)
    got_rows = read_topic(args.bootstrap, args.idle)

    got, dup, bad = {}, 0, []
    for r in got_rows:
        key = (r["symbol"], r["window"], r["window_start"])
        dup += key in got
        got[key] = r
        exp = expected.get(key)
        if exp is None:
            bad.append((key, "khong co trong oracle"))
            continue
        if fmt_s(parse_utc(r["window_start"]) + timedelta(seconds=SIZES[r["window"]])) != r["window_end"]:
            bad.append((key, f"window_end sai: {r['window_end']}"))
        for f in FIELDS:
            if not close_enough(r[f], exp[f]):
                bad.append((key, f"{f}: flink={r[f]} oracle={exp[f]}"))

    # nen chua dong: watermark chua vuot qua cuoi cua so (2s) cua tung coin, nen khong duoc phat ra
    last_ts = defaultdict(lambda: datetime.min.replace(tzinfo=timezone.utc))
    for e in events:
        if e["event_type"] == "trade":
            last_ts[e["symbol"]] = max(last_ts[e["symbol"]], parse_utc(e["timestamp"]))
    missing = [k for k in expected if k not in got]
    open_tail = [k for k in missing
                 if parse_utc(k[2]) + timedelta(seconds=SIZES[k[1]]) > min(last_ts.values()) - timedelta(seconds=2)]

    print(f"Trade trong file: {sum(e['event_type'] == 'trade' for e in events)} | "
          f"nen oracle: {len(expected)} | nen Flink: {len(got_rows)} (trung: {dup})")
    for name in SIZES:
        n_got = sum(k[1] == name for k in got)
        n_exp = sum(k[1] == name for k in expected)
        print(f"  {name}: Flink {n_got} / oracle {n_exp}")
    print(f"Nen lech: {len(bad)} | nen oracle chua co tu Flink: {len(missing)} "
          f"(trong do {len(open_tail)} nen cuoi chua dong cua so)")
    for key, why in bad[:20]:
        print("  LECH", key, why)

    # tham khao: nen 1m cua Flink so voi bar_1m cua Alpaca (Alpaca co the tinh them lenh khong co trong luong trade)
    bars = {(e["symbol"], fmt_s(parse_utc(e["timestamp"]))): e for e in events if e["event_type"] == "bar_1m"}
    pairs = [(got[k], bars[(k[0], k[2])]) for k in got if k[1] == "1m" and (k[0], k[2]) in bars]
    if pairs:
        close_eq = sum(math.isclose(g["close"], b["price"], rel_tol=1e-9) for g, b in pairs)
        vol_eq = sum(math.isclose(g["volume"], b["size"], rel_tol=1e-6) for g, b in pairs)
        print(f"So voi bar_1m Alpaca ({len(pairs)} nen 1m): close trung {close_eq}, volume trung {vol_eq}")

    ok = not bad and dup == 0 and len(missing) == len(open_tail)
    print("KET QUA:", "KHOP" if ok else "LECH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
