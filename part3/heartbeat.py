"""NIII-2: nhip thoi gian. Moi giay gui 1 ban tin "heartbeat" cho tung coin vao crypto.trades.

Flink chi chot nen khi thay ban tin moi hon cuoi nen (watermark). Lenh Alpaca thua, co khi vai phut moi co 1 lenh,
nen nen ra tre 46 s (p50). Heartbeat day watermark di tiep; job OHLCV chi gom event_type = 'trade' nen
heartbeat khong tao nen va khong doi gia, khoi luong.
"""

import json
import logging
import threading
from datetime import datetime, timezone

SYMBOLS = ("BTC/USD", "ETH/USD", "SOL/USD", "LTC/USD", "DOGE/USD")


def build(symbol: str) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"
    return {"event_type": "heartbeat", "symbol": symbol, "price": None, "size": None, "timestamp": now,
            "trade_id": None, "taker_side": None, "ingested_at": now}


def start(producer, topic: str, every: float = 1.0) -> threading.Event:
    """Chay nen cho den khi goi .set() tren Event tra ve. Gui cho ca 5 coin vi watermark tinh rieng tung partition."""
    stop = threading.Event()

    def run() -> None:
        while not stop.wait(every):
            try:
                for symbol in SYMBOLS:
                    producer.produce(topic, key=symbol.encode(), value=json.dumps(build(symbol)).encode())
                producer.poll(0)
            except BufferError:  # mat ket noi Redpanda lau, hang doi day: bo nhip nay, thu lai giay sau
                logging.getLogger("heartbeat").warning("Hang doi Kafka day, bo qua 1 nhip")

    threading.Thread(target=run, name="heartbeat", daemon=True).start()
    return stop
