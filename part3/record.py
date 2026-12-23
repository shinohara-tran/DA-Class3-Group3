"""Task III04 (1/2): Recorder ghi ban tin tu topic Redpanda `crypto.trades` ra file JSONL.

Ho tro 2 che do:
1. Ghi live (mac dinh): nghe topic `crypto.trades` tu Redpanda va ghi noi tiep (append)
   vao file `.jsonl` trong `data/recordings/` (co the chay cong don nhieu phien).
2. Tai 24h lich su (`--backfill-hours 24`): tai truc tiep 24 gio trades + bar 1 phut
   cua 5 coin tu Alpaca REST, sap xep theo thoi gian va xuat ra dung schema `crypto.trades`
   de phat lai demo bang `part3/replay.py`.

Cach chay:
    python part3/record.py                              # ghi live den khi Ctrl+C
    python part3/record.py --hours 24                   # ghi live toi da 24 gio
    python part3/record.py --backfill-hours 24          # tai luon 24 gio gan nhat tu Alpaca
"""

import argparse
import json
import logging
import os
import signal
import sys
import time
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alpaca.data.historical import CryptoHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest, CryptoTradesRequest
from alpaca.data.timeframe import TimeFrame
from confluent_kafka import Consumer, KafkaError
from dotenv import load_dotenv

COINS = ["BTC/USD", "ETH/USD", "SOL/USD", "LTC/USD", "DOGE/USD"]
TOPIC = "crypto.trades"
DEFAULT_OUTPUT = Path("data/recordings/trades_24h.jsonl")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("recorder")


def fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def normalize_taker_side(raw) -> str | None:
    if raw is None:
        return None
    val = str(raw).strip().upper()
    if val in ("B", "BUY"):
        return "B"
    if val in ("S", "SELL"):
        return "S"
    return val or None


def run_backfill(hours: float, output_path: Path) -> int:
    load_dotenv()
    api_key = os.getenv("ALPACA_API_KEY", "").strip()
    secret_key = os.getenv("ALPACA_SECRET_KEY", "").strip()
    client = (
        CryptoHistoricalDataClient(api_key, secret_key)
        if api_key and secret_key and not api_key.startswith("your_")
        else CryptoHistoricalDataClient()
    )

    end_dt = datetime.now(timezone.utc)
    start_dt = end_dt - timedelta(hours=hours)
    log.info(
        "Tai du lieu backfill %.1f gio (%s -> %s) cho 5 coin...",
        hours,
        fmt_utc(start_dt),
        fmt_utc(end_dt),
    )

    events: list[dict] = []
    counts: Counter[str] = Counter()

    for sym in COINS:
        trades = client.get_crypto_trades(
            CryptoTradesRequest(symbol_or_symbols=sym, start=start_dt, end=end_dt)
        ).data.get(sym, [])
        for t in trades:
            ts_str = fmt_utc(t.timestamp)
            tid = getattr(t, "id", None)
            taker = getattr(t, "tks", None)
            if taker is None:
                taker = getattr(t, "taker_side", None)
            events.append(
                {
                    "event_type": "trade",
                    "symbol": sym,
                    "price": float(t.price),
                    "size": float(t.size),
                    "timestamp": ts_str,
                    "trade_id": str(tid) if tid is not None else None,
                    "taker_side": normalize_taker_side(taker),
                    "ingested_at": ts_str,
                }
            )
            counts["trade"] += 1

        bars = client.get_crypto_bars(
            CryptoBarsRequest(
                symbol_or_symbols=sym,
                timeframe=TimeFrame.Minute,
                start=start_dt,
                end=end_dt,
            )
        ).data.get(sym, [])
        for b in bars:
            ts_str = fmt_utc(b.timestamp)
            events.append(
                {
                    "event_type": "bar_1m",
                    "symbol": sym,
                    "price": float(b.close),
                    "size": float(b.volume),
                    "timestamp": ts_str,
                    "trade_id": None,
                    "taker_side": None,
                    "ingested_at": ts_str,
                }
            )
            counts["bar_1m"] += 1

        log.info("[OK] %s: %d trades, %d bar_1m", sym, len(trades), len(bars))

    events.sort(key=lambda e: (e["timestamp"], 0 if e["event_type"] == "trade" else 1))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="\n") as f:
        for ev in events:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    size_mb = output_path.stat().st_size / (1024 * 1024)
    log.info(
        "Hoan tat backfill -> %s | tong=%d (trade=%d, bar_1m=%d) | %.2f MB",
        output_path,
        len(events),
        counts["trade"],
        counts["bar_1m"],
        size_mb,
    )
    return 0


def run_live_recorder(
    output_path: Path,
    hours: float,
    from_beginning: bool,
    group_id: str,
) -> int:
    load_dotenv()
    bootstrap = os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092").strip()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap,
            "group.id": group_id,
            "auto.offset.reset": "earliest" if from_beginning else "latest",
            "enable.auto.commit": True,
        }
    )
    consumer.subscribe([TOPIC])

    stop_requested = False

    def handle_sigint(_sig, _frame):
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, handle_sigint)

    deadline = time.monotonic() + hours * 3600 if hours > 0 else None
    counts: Counter[str] = Counter()
    total = 0

    log.info(
        "Bat dau ghi live | broker=%s | topic=%s | output=%s | max_hours=%.2f",
        bootstrap,
        TOPIC,
        output_path,
        hours,
    )

    try:
        with output_path.open("a", encoding="utf-8", newline="\n") as f:
            while not stop_requested:
                if deadline is not None and time.monotonic() >= deadline:
                    log.info("Da du thoi gian ghi %.2f gio, dung recorder.", hours)
                    break

                msg = consumer.poll(1.0)
                if msg is None:
                    continue
                if msg.error():
                    if msg.error().code() == KafkaError._PARTITION_EOF:
                        continue
                    log.error("Loi consumer: %s", msg.error())
                    continue

                raw = msg.value().decode("utf-8").strip()
                if not raw:
                    continue
                try:
                    obj = json.loads(raw)
                except json.JSONDecodeError:
                    log.warning("Bo qua ban tin khong phai JSON hop le")
                    continue

                if obj.get("event_type") == "heartbeat":  # nhip thoi gian, khong phai du lieu thi truong
                    continue

                f.write(json.dumps(obj, ensure_ascii=False) + "\n")
                total += 1
                counts[obj.get("event_type", "unknown")] += 1
                if total % 20 == 0 or total <= 5:
                    f.flush()
                    log.info(
                        "Da ghi %d ban tin (trade=%d, bar_1m=%d)",
                        total,
                        counts["trade"],
                        counts["bar_1m"],
                    )
            f.flush()
    finally:
        consumer.close()
        log.info(
            "Da dong recorder | tong_ghi=%d (trade=%d, bar_1m=%d) -> %s",
            total,
            counts["trade"],
            counts["bar_1m"],
            output_path,
        )

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Recorder ghi crypto.trades ra JSONL (live hoac backfill 24h)"
    )
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="Duong dan file JSONL dau ra (mac dinh: data/recordings/trades_24h.jsonl)",
    )
    parser.add_argument(
        "--hours",
        type=float,
        default=0.0,
        help="So gio ghi live (0 = chay lien tuc den khi Ctrl+C)",
    )
    parser.add_argument(
        "--from-beginning",
        action="store_true",
        help="Doc tu dau topic thay vi chi doc ban tin moi",
    )
    parser.add_argument(
        "--group-id",
        default="crypto-trades-recorder",
        help="Kafka consumer group id",
    )
    parser.add_argument(
        "--backfill-hours",
        type=float,
        default=0.0,
        help="Neu > 0, tai truc tiep N gio trades + bar 1m tu Alpaca REST ra file JSONL",
    )
    args = parser.parse_args()

    out = Path(args.output)
    if args.backfill_hours > 0:
        return run_backfill(args.backfill_hours, out)
    return run_live_recorder(out, args.hours, args.from_beginning, args.group_id)


if __name__ == "__main__":
    sys.exit(main())
