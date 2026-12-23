"""Task III04 (2/2): Replay phat lai file ghi JSONL vao topic Redpanda `crypto.trades`
o toc do x1 hoac x10 de demo toan luong (Flink -> Dashboard).

Cach chay:
    python part3/replay.py --input data/recordings/trades_24h.jsonl --speed 1
    python part3/replay.py --input data/recordings/trades_24h.jsonl --speed 10
    python part3/replay.py --input data/recordings/trades_24h.jsonl --speed 10 --shift-time --limit 50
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

from confluent_kafka import Producer
from dotenv import load_dotenv

import heartbeat

TOPIC = "crypto.trades"
DEFAULT_INPUT = Path("data/recordings/trades_24h.jsonl")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("replay")


def parse_utc(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)


def fmt_utc(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Phat lai file JSONL trades vao Redpanda topic crypto.trades"
    )
    parser.add_argument(
        "--input",
        default=str(DEFAULT_INPUT),
        help="File JSONL da ghi (mac dinh: data/recordings/trades_24h.jsonl)",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="Toc do phat lai (VD: 1 = x1 thoi gian that, 10 = x10 demo nhanh)",
    )
    parser.add_argument(
        "--max-sleep",
        type=float,
        default=2.0,
        help="Gioi han thoi gian cho toi da giua 2 ban tin (giay) de demo khong bi dung lau",
    )
    parser.add_argument(
        "--shift-time",
        action="store_true",
        help="Dich timestamp ve thoi diem hien tai (giu nguyen khoang cach giua cac su kien)",
    )
    parser.add_argument(
        "--stamp-now",
        action="store_true",
        help="NIII-2: dong dau trade bang gio luc gui, de do do tre dung ca khi --speed 10 "
             "(--shift-time o x10 lam gio su kien chay nhanh hon dong ho that)",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="So ban tin toi da can phat lai (0 = phat het file)",
    )
    parser.add_argument(
        "--topic",
        default=TOPIC,
        help="Ten topic Redpanda dich (mac dinh: crypto.trades)",
    )
    args = parser.parse_args()

    if args.speed <= 0:
        log.error("--speed phai lon hon 0")
        return 1

    input_path = Path(args.input)
    if not input_path.exists():
        log.error("Khong tim thay file dau vao: %s", input_path)
        return 1

    load_dotenv()
    bootstrap = os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092").strip()

    producer = Producer(
        {
            "bootstrap.servers": bootstrap,
            "client.id": "crypto-trades-replay",
            "acks": "all",
            "linger.ms": 5,
        }
    )

    stop_requested = False

    def handle_sigint(_sig, _frame):
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, handle_sigint)

    delivery_errors = 0

    def on_delivery(err, _msg) -> None:
        nonlocal delivery_errors
        if err is not None:
            delivery_errors += 1
            log.error("Loi gui ban tin replay: %s", err)

    counts: Counter[str] = Counter()
    sent = 0
    prev_event_ts: datetime | None = None
    time_offset: timedelta | None = None

    log.info(
        "Bat dau replay | file=%s | broker=%s | topic=%s | speed=x%.1f | shift_time=%s",
        input_path,
        bootstrap,
        args.topic,
        args.speed,
        args.shift_time,
    )

    # Chi --stamp-now chay theo dong ho that; cac che do khac heartbeat gio hien tai se lam lenh cu bi coi la den muon.
    beat = heartbeat.start(producer, args.topic) if args.stamp_now else None
    try:
        with input_path.open("r", encoding="utf-8") as f:
            for line in f:
                if stop_requested:
                    log.info("Nhan Ctrl+C, dung replay...")
                    break
                if args.limit > 0 and sent >= args.limit:
                    break

                line = line.strip()
                if not line:
                    continue
                payload = json.loads(line)
                event_ts = parse_utc(payload["timestamp"])

                if prev_event_ts is not None:
                    delta = (event_ts - prev_event_ts).total_seconds()
                    if delta > 0:
                        sleep_s = min(delta / args.speed, args.max_sleep)
                        if sleep_s > 0:
                            time.sleep(sleep_s)
                prev_event_ts = event_ts

                now_utc = datetime.now(timezone.utc)
                if args.shift_time:
                    if time_offset is None:
                        time_offset = now_utc - event_ts
                    payload["timestamp"] = fmt_utc(event_ts + time_offset)

                if args.stamp_now:
                    # bar_1m cua Alpaca mang gio dau phut, luon cham hon trade
                    lag = timedelta(minutes=1) if payload["event_type"] == "bar_1m" else timedelta()
                    payload["timestamp"] = fmt_utc(now_utc - lag)

                payload["ingested_at"] = fmt_utc(now_utc)
                symbol = str(payload["symbol"])

                producer.produce(
                    topic=args.topic,
                    key=symbol.encode("utf-8"),
                    value=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                    on_delivery=on_delivery,
                )
                producer.poll(0)

                sent += 1
                counts[payload.get("event_type", "unknown")] += 1
                if sent <= 5 or sent % 50 == 0:
                    log.info(
                        "Da replay %d ban tin (trade=%d, bar_1m=%d) | moi nhat: %s %s %.6g",
                        sent,
                        counts["trade"],
                        counts["bar_1m"],
                        payload["event_type"],
                        symbol,
                        payload["price"],
                    )
    finally:
        if beat:
            beat.set()
        remaining = producer.flush(5)
        log.info(
            "Hoan tat replay | tong=%d (trade=%d, bar_1m=%d) | loi=%d | chua_gui=%d",
            sent,
            counts["trade"],
            counts["bar_1m"],
            delivery_errors,
            remaining,
        )

    return 0 if delivery_errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
