"""Task III13: cham cam xuc tieu de tin bang FinBERT (ProsusAI/finbert).

Hai che do:
    # Doc news.raw, cham, gui news.sentiment (chay song song voi news_producer --live)
    python part3/sentiment.py --stream
    # Cham file tin lich su, ghi data/raw/news_sentiment.jsonl (dau vao cho III15)
    python part3/sentiment.py --file data/raw/news_raw.jsonl

Message dung schema docs/schema.md muc 2.5: score = prob_positive - prob_negative.
"""

import argparse
import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path

MODEL = "ProsusAI/finbert"
IN_TOPIC, OUT_TOPIC = "news.raw", "news.sentiment"
KEEP = ("news_id", "title", "summary", "url", "source", "published_at", "symbols")

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S")
log = logging.getLogger("sentiment")


def load_classifier(model: str = MODEL):
    """Tra ve ham nhan list tieu de, tra list dict {nhan: xac suat} cho ca 3 nhan."""
    from transformers import pipeline
    clf = pipeline("text-classification", model=model, top_k=None, truncation=True, max_length=128)
    return lambda texts: [{d["label"].lower(): d["score"] for d in out} for out in clf(texts, batch_size=32)]


def to_sentiment(raw: dict, probs: dict) -> dict:
    p, n, u = probs.get("positive", 0.0), probs.get("negative", 0.0), probs.get("neutral", 0.0)
    return {
        **{k: raw.get(k) for k in KEEP},
        "label": max(("positive", p), ("negative", n), ("neutral", u), key=lambda x: x[1])[0],
        "score": round(p - n, 4),
        "prob_positive": round(p, 4),
        "prob_negative": round(n, 4),
        "prob_neutral": round(u, 4),
        "scored_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }


def score_file(path: Path, out: Path, classify, batch: int = 256) -> int:
    rows = [json.loads(l) for l in path.open(encoding="utf-8") if l.strip()]
    done = set()
    if out.exists():
        done = {json.loads(l)["news_id"] for l in out.open(encoding="utf-8") if l.strip()}
    todo = [r for r in rows if r["news_id"] not in done]
    log.info("%d tin, %d da cham, can cham %d", len(rows), len(done), len(todo))
    with out.open("a", encoding="utf-8") as f:
        for i in range(0, len(todo), batch):
            chunk = todo[i:i + batch]
            for raw, probs in zip(chunk, classify([r["title"] for r in chunk])):
                f.write(json.dumps(to_sentiment(raw, probs), ensure_ascii=False) + "\n")
            log.info("Da cham %d/%d", min(i + batch, len(todo)), len(todo))
    return len(todo)


def parse_raw(value: bytes) -> dict | None:
    """Ban tin news.raw hop le, None neu hong: mot ban tin loi khong duoc lam dung ca luong cham diem."""
    try:
        raw = json.loads(value)
        return raw if raw["news_id"] and raw["title"].strip() else None
    except (ValueError, TypeError, KeyError, AttributeError):
        return None


def stream(classify, bootstrap: str) -> None:
    from confluent_kafka import Consumer, Producer

    consumer = Consumer({"bootstrap.servers": bootstrap, "group.id": "finbert-sentiment",
                         "auto.offset.reset": "earliest", "enable.auto.commit": False})
    producer = Producer({"bootstrap.servers": bootstrap, "client.id": "finbert-sentiment", "acks": "all"})
    consumer.subscribe([IN_TOPIC])
    log.info("Doc %s -> cham FinBERT -> %s (Ctrl+C de dung)", IN_TOPIC, OUT_TOPIC)
    try:
        while True:
            msgs = consumer.consume(num_messages=32, timeout=1.0)
            good = [m for m in msgs if m.error() is None]
            for m in msgs:
                if m.error():
                    log.error("Loi doc %s: %s", IN_TOPIC, m.error())
            if not good:
                continue
            raws = [r for r in (parse_raw(m.value()) for m in good) if r]
            if len(raws) < len(good):
                log.warning("Bo qua %d ban tin hong trong %s", len(good) - len(raws), IN_TOPIC)
            for raw, probs in zip(raws, classify([r["title"] for r in raws]) if raws else []):
                msg = to_sentiment(raw, probs)
                producer.produce(OUT_TOPIC, key=msg["news_id"].encode(),
                                 value=json.dumps(msg, ensure_ascii=False).encode("utf-8"))
                log.info("[%s %+.2f] %s", msg["label"], msg["score"], msg["title"][:80])
            if producer.flush(10) == 0:
                consumer.commit(asynchronous=False)  # chi commit sau khi da gui xong ket qua
    except KeyboardInterrupt:
        log.info("Dung")
    finally:
        consumer.close()


def main() -> int:
    ap = argparse.ArgumentParser(description="FinBERT: news.raw -> news.sentiment")
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--stream", action="store_true")
    mode.add_argument("--file", type=Path, help="File news_raw.jsonl")
    ap.add_argument("--out", type=Path, default=Path("data/raw/news_sentiment.jsonl"))
    args = ap.parse_args()

    classify = load_classifier()
    if args.stream:
        from dotenv import load_dotenv
        load_dotenv()
        stream(classify, os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092"))
    else:
        score_file(args.file, args.out, classify)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
