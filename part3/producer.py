"""Task III02: Producer Alpaca CryptoDataStream.

Nhan luong trades va bar 1 phut (bar_1m) theo thoi gian thuc cua 5 coin tu Alpaca
va day JSON chuan docs/schema.md vao topic Redpanda `crypto.trades`.

Cach chay:
    python part3/producer.py
    python part3/producer.py --duration 70   # chay thu 70 giay roi tu dung
"""

import argparse
import asyncio
import json
import logging
import os
import signal
import sys
from collections import Counter
from datetime import datetime, timezone

from alpaca.data.enums import CryptoFeed
from alpaca.data.live.crypto import CryptoDataStream
from confluent_kafka import Producer
from dotenv import load_dotenv

import heartbeat

COINS = ["BTC/USD", "ETH/USD", "SOL/USD", "LTC/USD", "DOGE/USD"]
TOPIC = "crypto.trades"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("producer")


def fmt_utc(dt: datetime) -> str:
    """Dinh dang datetime sang UTC ISO 8601 co mili-giay (YYYY-MM-DDTHH:MM:SS.fffZ)."""
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def now_utc_str() -> str:
    return fmt_utc(datetime.now(timezone.utc))


def normalize_taker_side(raw) -> str | None:
    if raw is None:
        return None
    val = str(raw).strip().upper()
    if val in ("B", "BUY"):
        return "B"
    if val in ("S", "SELL"):
        return "S"
    return val or None


def build_trade_payload(trade) -> dict:
    trade_id = getattr(trade, "id", None)
    taker = getattr(trade, "tks", None)
    if taker is None:
        taker = getattr(trade, "taker_side", None)
    return {
        "event_type": "trade",
        "symbol": str(trade.symbol),
        "price": float(trade.price),
        "size": float(trade.size),
        "timestamp": fmt_utc(trade.timestamp),
        "trade_id": str(trade_id) if trade_id is not None else None,
        "taker_side": normalize_taker_side(taker),
        "ingested_at": now_utc_str(),
    }


def build_bar_payload(bar) -> dict:
    return {
        "event_type": "bar_1m",
        "symbol": str(bar.symbol),
        "price": float(bar.close),
        "size": float(bar.volume),
        "timestamp": fmt_utc(bar.timestamp),
        "trade_id": None,
        "taker_side": None,
        "ingested_at": now_utc_str(),
    }


def resolve_feed(feed_str: str) -> CryptoFeed:
    key = feed_str.strip().lower()
    if key == "us":
        return CryptoFeed.US
    if key == "us-1":
        return CryptoFeed.US_1
    if key == "eu-1":
        return CryptoFeed.EU_1
    return CryptoFeed.US


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Producer Alpaca CryptoDataStream -> Redpanda crypto.trades"
    )
    parser.add_argument(
        "--duration",
        type=int,
        default=0,
        help="So giay chay thu roi tu dung (0 = chay lien tuc den khi Ctrl+C)",
    )
    parser.add_argument("--no-heartbeat", action="store_true", help="NIII-2: tat nhip thoi gian (de do do tre truoc khi sua)")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.getenv("ALPACA_API_KEY", "").strip()
    secret_key = os.getenv("ALPACA_SECRET_KEY", "").strip()
    feed_name = os.getenv("ALPACA_DATA_FEED", "us").strip()
    bootstrap = os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092").strip()

    if not api_key or not secret_key or api_key.startswith("your_"):
        log.error("Thieu ALPACA_API_KEY hoac ALPACA_SECRET_KEY hop le trong file .env")
        return 1

    kafka_producer = Producer(
        {
            "bootstrap.servers": bootstrap,
            "client.id": "alpaca-crypto-producer",
            "acks": "all",
            "linger.ms": 5,
        }
    )

    stats: Counter[str] = Counter()
    delivery_errors = 0

    def on_delivery(err, msg) -> None:
        nonlocal delivery_errors
        if err is not None:
            delivery_errors += 1
            log.error("Loi gui ban tin vao %s: %s", TOPIC, err)

    def publish(payload: dict) -> None:
        symbol = payload["symbol"]
        kafka_producer.produce(
            topic=TOPIC,
            key=symbol.encode("utf-8"),
            value=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            on_delivery=on_delivery,
        )
        kafka_producer.poll(0)
        stats[payload["event_type"]] += 1
        stats[f"sym:{symbol}"] += 1
        total = stats["trade"] + stats["bar_1m"]
        if total <= 5 or total % 20 == 0 or payload["event_type"] == "bar_1m":
            log.info(
                "[%s] %s price=%.6g size=%.6g ts=%s (tong: trade=%d, bar_1m=%d)",
                payload["event_type"],
                symbol,
                payload["price"],
                payload["size"],
                payload["timestamp"],
                stats["trade"],
                stats["bar_1m"],
            )

    async def on_trade(trade) -> None:
        publish(build_trade_payload(trade))

    async def on_bar(bar) -> None:
        publish(build_bar_payload(bar))

    stream = CryptoDataStream(api_key, secret_key, feed=resolve_feed(feed_name))
    stream.subscribe_trades(on_trade, *COINS)
    stream.subscribe_bars(on_bar, *COINS)

    async def run_stream() -> None:
        log.info(
            "Khoi dong Producer | feed=%s | broker=%s | topic=%s | coins=%s",
            feed_name,
            bootstrap,
            TOPIC,
            ", ".join(COINS),
        )
        stream_task = asyncio.create_task(stream._run_forever())

        if args.duration > 0:
            log.info("Che do chay thu trong %d giay...", args.duration)
            try:
                await asyncio.sleep(args.duration)
            finally:
                await stream.stop_ws()
                stream_task.cancel()
                try:
                    await stream_task
                except asyncio.CancelledError:
                    pass
        else:
            await stream_task

    beat = None if args.no_heartbeat else heartbeat.start(kafka_producer, TOPIC)
    try:
        asyncio.run(run_stream())
    except KeyboardInterrupt:
        log.info("Nhan Ctrl+C, dang dung producer...")
    finally:
        if beat:
            beat.set()
        remaining = kafka_producer.flush(5)
        log.info(
            "Da dong producer | trade=%d | bar_1m=%d | loi=%d | chua_gui=%d",
            stats["trade"],
            stats["bar_1m"],
            delivery_errors,
            remaining,
        )

    return 0 if delivery_errors == 0 else 1


if __name__ == "__main__":
    signal.signal(signal.SIGINT, signal.default_int_handler)
    sys.exit(main())
