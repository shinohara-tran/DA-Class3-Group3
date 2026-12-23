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
# NIII-4: "DOGE" viet hoa chi tinh la coin khi tieu de co ngu canh crypto va khong co ngu canh chinh phu.
# Mo ho thi bo: thieu 1 tin DOGE re hon gan nham tin chinh tri vao gia coin.
DOGE_TICKER = re.compile(r"\b(?-i:DOGE)\b")
DOGE_CRYPTO = re.compile(r"\b(?:crypto\w*|coins?|tokens?|memecoins?|meme\s+coins?|altcoins?|ETFs?|whales?|binance|"
                         r"coinbase|robinhood|price|rall(?:y|ies)|surges?|soars?|jumps?|slides?|plunges?|bitcoin|BTC|XRP|SHIB)\b", re.I)
DOGE_GOV = re.compile(r"government|\bfederal\b|\bagenc(?:y|ies)\b|\bcuts?\b|\blayoffs?\b|\bcongress\b|"
                      r"\bwhite\s+house\b|\bpentagon\b|\bIRS\b|\bspending\b|\bcontracts?\b", re.I)
# Ten trung ma coin nhung khong phai coin: 35 trong 40 tin "Litecoin" cu that ra la cua quy nha duong lao LTC Properties.
# Xoa ten nay khoi tieu de truoc khi tim coin.
LOOKALIKE = re.compile(r"\b(?:(?-i:LTC)\s+Properties|long[- ]term\s+care\s+\(LTC\)|(?-i:SOL)\s+(?:S\.?p\.?A\b|Group\b)|(?-i:SOL)-X\b|Shinhan\s+(?-i:SOL)\b|"
                       r"(?:ratings?|price\s+target|estimates)\s+(?:on|for)\s+(?-i:SOL|LTC)\b|NYSE:\s*(?:LTC|SOL)\b|Solana\s+(?:IOCG|copper)\b|"
                       r"(?-i:ETH)\s+(?:Z(?:u|\u00fc)rich|Learning)\b|London\s+(?-i:BTC)\s+Company|(?-i:BTC)\s+pipeline\b)", re.I)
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


def match_coins(title: str) -> list[str]:
    title = LOOKALIKE.sub(" ", title)
    coins = [c for c, kw in KEYWORDS.items() if kw.search(title)]
    if DOGE_TICKER.search(title) and DOGE_CRYPTO.search(title) and not DOGE_GOV.search(title):
        coins.append("DOGE/USD")
    return coins


def drop_lookalikes(title: str, symbols: list[str]) -> list[str]:
    """Loc lai tin da luu hoac da cham bang luat cu: bo coin chi co mat vi trung ten."""
    return [s for s in symbols if s in match_coins(title)] if LOOKALIKE.search(title) else list(symbols)


def is_english(title: str) -> bool:
    # FinBERT chi hoc tieng Anh; tieu de co chu cai ngoai ASCII coi nhu khong phai tieng Anh.
    # shortcut: ten rieng co dau (Societe Generale viet co dau) cung bi bo, doi sang bo nhan dien ngon ngu neu nguon co nhieu tin nhu vay.
    return not any(ch.isalpha() and ord(ch) > 127 for ch in title)


def title_key(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()


def to_news_raw(item) -> dict | None:
    """Doi 1 tin Alpaca (object hoac dict) sang message news.raw.

    Coin lay tu ma Alpaca gan cho tin hoac tu khoa trong tieu de.
    Tra None khi tin khong nhac toi coin nao trong 5 coin cua nhom hoac thieu tieu de.
    """
    get = item.get if isinstance(item, dict) else lambda k, d=None: getattr(item, k, d)
    title = (get("headline") or "").strip()
    symbols = [NEWS_SYMBOLS[s] for s in (get("symbols") or []) if s in NEWS_SYMBOLS]
    symbols += match_coins(title)
    if not symbols or not title or not is_english(title):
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
    """Ghi message vao file JSONL (chong trung theo news_id va theo tieu de trong 24h) va, neu co, vao Redpanda."""

    def __init__(self, out_path: Path, bootstrap: str | None):
        self.out_path = out_path
        out_path.parent.mkdir(parents=True, exist_ok=True)
        self.seen = set()
        self.titles = {}  # NIII-4: cung 1 tin dang lai (cap nhat, nguon khac) khong duoc tinh 2 lan vao sentiment
        self.duplicates = 0
        if out_path.exists():
            with out_path.open(encoding="utf-8") as f:
                for m in (json.loads(line) for line in f if line.strip()):
                    self.seen.add(m["news_id"])
                    self.titles[title_key(m["title"])] = m["published_at"]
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
        key, at = title_key(msg["title"]), msg["published_at"]
        prev = self.titles.get(key)
        if prev and at and abs((datetime.fromisoformat(at.replace("Z", "+00:00"))
                         - datetime.fromisoformat(prev.replace("Z", "+00:00"))).total_seconds()) < 86400:
            self.duplicates += 1
            return False
        self.titles[key] = at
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

    from dotenv import load_dotenv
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
        log.info("Da ghi %d tin moi vao %s%s; bo %d tin trung tieu de trong 24h", sink.sent, args.out,
                 "" if args.no_kafka else f" va topic {TOPIC}", sink.duplicates)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
