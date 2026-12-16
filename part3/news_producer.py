"""Task III12: thu tin crypto tu Alpaca News API, gui vao topic `news.raw`.

Hai che do:
    # Lay tin lich su (REST), ghi file data/raw/news_raw.jsonl va gui vao news.raw
    python part3/news_producer.py --backfill-start 2025-01-01
    # Chi ghi file, khong can Redpanda (dung cho III15)
    python part3/news_producer.py --backfill-start 2025-01-01 --no-kafka
    # Nghe tin real-time (WebSocket), gui vao news.raw va ghi tiep vao file
    python part3/news_producer.py --live

Message dung dung schema docs/schema.md muc 2.4. Key = news_id.
"""

import argparse
import json
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

COINS = ["BTC/USD", "ETH/USD", "SOL/USD", "LTC/USD", "DOGE/USD"]
# Alpaca News ghi ma crypto khong co dau "/": BTCUSD
NEWS_SYMBOLS = {c.replace("/", ""): c for c in COINS}
# Alpaca/Benzinga hau nhu khong gan ma crypto cho tin, nen nhan dien coin qua tu khoa trong tieu de.
# Ma viet hoa (BTC, ETH...) so khop phan biet hoa thuong; "DOGE" bi bo vi trung ten co quan DOGE cua My.
KEYWORDS = {
    "BTC/USD": re.compile(r"\bbitcoins?\b|\b(?-i:BTC)\b", re.I),
    "ETH/USD": re.compile(r"\bethereum\b|\bether\b|\b(?-i:ETH)\b", re.I),
    "SOL/USD": re.compile(r"\bsolana\b|\b(?-i:SOL)\b", re.I),
    "LTC/USD": re.compile(r"\blitecoin\b|\b(?-i:LTC)\b", re.I),
    "DOGE/USD": re.compile(r"\bdogecoin\b", re.I),
}
TOPIC = "news.raw"
DEFAULT_OUT = Path("data/raw/news_raw.jsonl")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S")
log = logging.getLogger("news_producer")


def fmt_utc(dt) -> str | None:
    if dt is None:
        return None
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt.replace("Z", "+00:00"))
    if dt.tzinfo is None:  # Alpaca tra gio UTC; gan tz neu thu vien bo mat
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now_utc_str() -> str:
    return fmt_utc(datetime.now(timezone.utc))


def to_news_raw(item) -> dict | None:
    """Doi 1 tin Alpaca (object hoac dict) sang message news.raw.

    Coin lay tu ma Alpaca gan cho tin hoac tu khoa trong tieu de.
    Tra None khi tin khong nhac toi coin nao trong 5 coin cua nhom hoac thieu tieu de.
    """
    get = item.get if isinstance(item, dict) else lambda k, d=None: getattr(item, k, d)
    title = (get("headline") or "").strip()
    symbols = [NEWS_SYMBOLS[s] for s in (get("symbols") or []) if s in NEWS_SYMBOLS]
    symbols += [c for c, kw in KEYWORDS.items() if kw.search(title)]
    if not symbols or not title:
        return None
    return {
        "news_id": str(get("id")),
        "title": title,
        "summary": (get("summary") or "").strip(),
        "url": get("url") or "",
        "source": (get("source") or "").lower(),
        "author": get("author") or None,
        "published_at": fmt_utc(get("created_at")),
        "symbols": sorted(set(symbols)),
        "fetched_at": now_utc_str(),
    }


class Sink:
    """Ghi message vao file JSONL (chong trung theo news_id) va, neu co, vao Redpanda."""

    def __init__(self, out_path: Path, bootstrap: str | None):
        self.out_path = out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        self.seen = set()
        if out_path.exists():
            with out_path.open(encoding="utf-8") as f:
                self.seen = {json.loads(line)["news_id"] for line in f if line.strip()}
        self.file = out_path.open("a", encoding="utf-8")
        self.producer = None
        if bootstrap:
            from confluent_kafka import Producer
            self.producer = Producer({"bootstrap.servers": bootstrap, "client.id": "news-producer", "acks": "all"})
        self.sent = 0

    def put(self, msg: dict) -> bool:
        if msg["news_id"] in self.seen:
            return False
        self.seen.add(msg["news_id"])
        line = json.dumps(msg, ensure_ascii=False)
        self.file.write(line + "\n")
        if self.producer:
            self.producer.produce(TOPIC, key=msg["news_id"].encode(), value=line.encode("utf-8"),
                                  on_delivery=lambda err, _: err and log.error("Loi gui %s: %s", TOPIC, err))
            self.producer.poll(0)
        self.sent += 1
        return True

    def close(self):
        self.file.close()
        if self.producer:
            self.producer.flush(10)


def backfill(sink: Sink, api_key: str, secret: str, start: datetime, end: datetime) -> None:
    from alpaca.data.historical.news import NewsClient
    from alpaca.data.requests import NewsRequest

    client = NewsClient(api_key, secret)
    # Lay theo tung thang de moi lan goi nho, loi giua chung van giu duoc phan da lay
    cur = start
    while cur < end:
        nxt = min(datetime(cur.year + cur.month // 12, cur.month % 12 + 1, 1, tzinfo=timezone.utc), end)
        # Khong loc theo ma: lay het tin roi loc bang tu khoa (Alpaca it khi gan ma crypto)
        req = NewsRequest(start=cur, end=nxt, sort="asc")
        news = client.get_news(req).data.get("news", [])
        kept = sum(sink.put(m) for m in map(to_news_raw, news) if m)
        log.info("%s: %d tin tu Alpaca, %d tin crypto moi", cur.strftime("%Y-%m"), len(news), kept)
        cur = nxt


def live(sink: Sink, api_key: str, secret: str) -> None:
    from alpaca.data.live.news import NewsDataStream

    async def on_news(item):
        msg = to_news_raw(item)
        if msg and sink.put(msg):
            log.info("[news] %s | %s", ",".join(msg["symbols"]), msg["title"][:90])

    stream = NewsDataStream(api_key, secret)
    stream.subscribe_news(on_news, "*")  # nghe moi tin, to_news_raw loc tin crypto
    log.info("Dang nghe tin real-time cho %s (Ctrl+C de dung)", ", ".join(COINS))
    stream.run()


def main() -> int:
    ap = argparse.ArgumentParser(description="Alpaca News -> news.raw")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--backfill-start", help="Ngay bat dau lay tin lich su, VD 2025-01-01")
    mode.add_argument("--live", action="store_true", help="Nghe tin real-time")
    ap.add_argument("--backfill-end", help="Ngay ket thuc (mac dinh: bay gio)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--no-kafka", action="store_true", help="Chi ghi file, khong gui Redpanda")
    args = ap.parse_args()

    load_dotenv()
    key, secret = os.getenv("ALPACA_API_KEY", "").strip(), os.getenv("ALPACA_SECRET_KEY", "").strip()
    if not key or not secret or key.startswith("your_"):
        log.error("Thieu ALPACA_API_KEY hoac ALPACA_SECRET_KEY hop le trong file .env")
        return 1
    bootstrap = None if args.no_kafka else os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092")
    sink = Sink(args.out, bootstrap)
    try:
        if args.live:
            live(sink, key, secret)
        else:
            utc = lambda s: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
            end = utc(args.backfill_end) if args.backfill_end else datetime.now(timezone.utc)
            backfill(sink, key, secret, utc(args.backfill_start), end)
    except KeyboardInterrupt:
        log.info("Dung producer")
    finally:
        sink.close()
        log.info("Da ghi %d tin moi vao %s%s", sink.sent, args.out, "" if args.no_kafka else f" va topic {TOPIC}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
