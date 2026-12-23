"""Test logic III12–III15 bang du lieu gia, khong can Alpaca, Redpanda hay tai model.

    python -m pytest part3/test_sentiment_pipeline.py -q
"""

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import compare_sentiment_models as cmp  # noqa: E402
import news_producer as npd  # noqa: E402
import sentiment as snt  # noqa: E402
import sentiment_leadlag as ll  # noqa: E402


def test_to_news_raw_maps_symbols_and_drops_other_coins():
    item = SimpleNamespace(id=1, headline=" BTC jumps ", summary=None, url="u", source="Benzinga", author="",
                           created_at="2026-12-15T08:25:00Z", symbols=["BTCUSD", "COIN", "ETHUSD"])
    m = npd.to_news_raw(item)
    assert m["symbols"] == ["BTC/USD", "ETH/USD"] and m["title"] == "BTC jumps"
    assert m["news_id"] == "1" and m["source"] == "benzinga" and m["author"] is None
    assert m["published_at"] == "2026-12-15T08:25:00Z" and m["summary"] == ""
    assert npd.to_news_raw({"id": 2, "headline": "x", "symbols": ["AAPL"]}) is None


def test_sink_dedups_across_runs(tmp_path):
    out = tmp_path / "raw.jsonl"
    msg = npd.to_news_raw({"id": 7, "headline": "DOGE", "symbols": ["DOGEUSD"], "created_at": "2026-01-01T00:00:00Z"})
    s = npd.Sink(out, None)
    assert s.put(msg) and not s.put(msg)
    s.close()
    s2 = npd.Sink(out, None)  # chay lai: tin cu khong ghi lan 2
    assert not s2.put(msg)
    s2.close()
    assert len(out.read_text().splitlines()) == 1


def test_to_sentiment_score_and_label():
    r = snt.to_sentiment({"news_id": "1", "title": "t", "symbols": ["BTC/USD"]},
                         {"positive": 0.7, "negative": 0.1, "neutral": 0.2})
    assert r["label"] == "positive" and r["score"] == 0.6
    assert set(r) >= {"url", "published_at", "prob_neutral", "scored_at"}


def test_score_file_resumes(tmp_path):
    raw = tmp_path / "raw.jsonl"
    raw.write_text("\n".join(json.dumps({"news_id": str(i), "title": f"t{i}", "symbols": ["BTC/USD"]}) for i in range(5)))
    out = tmp_path / "sent.jsonl"
    stub = lambda titles: [{"positive": 0.1, "negative": 0.8, "neutral": 0.1}] * len(titles)
    assert snt.score_file(raw, out, stub, batch=2) == 5
    assert snt.score_file(raw, out, stub) == 0  # chay lai khong cham trung
    assert json.loads(out.read_text().splitlines()[0])["label"] == "negative"


def test_sample_and_evaluate(tmp_path):
    raw = tmp_path / "raw.jsonl"
    raw.write_text("\n".join(json.dumps({"news_id": str(i), "title": f"t{i}", "symbols": [c]})
                             for i, c in enumerate(["BTC/USD", "ETH/USD"] * 30)))
    picked = cmp.sample(raw, tmp_path / "lab.csv", per_coin=20)
    assert len(picked) == 40 and len({p["news_id"] for p in picked}) == 40
    rows = [{"label": l} for l in ["positive", "neutral", "negative", "neutral"]]
    summary, matrix = cmp.evaluate(rows, {"A": ["positive", "neutral", "negative", "neutral"],
                                          "B": ["neutral"] * 4})
    assert summary[1][1] == 1.0 and summary[2][1] == 0.5 and summary[3][0] == "A so với B"
    assert len(matrix) == 1 + 2 * 3


def test_leadlag_finds_next_hour_signal(tmp_path):
    rng = np.random.default_rng(0)
    hours = pd.date_range("2025-01-01", periods=400, freq="h", tz="UTC")
    s = rng.normal(size=len(hours))
    ret = np.r_[0, 0.01 * s[:-1]] + rng.normal(scale=0.001, size=len(hours))  # ret[h] theo sent[h-1]
    close = 100 * np.exp(np.cumsum(ret))
    db = tmp_path / "h.sqlite"
    with sqlite3.connect(db) as c:
        pd.DataFrame({"symbol": "BTC/USD", "timestamp": hours.strftime("%Y-%m-%dT%H:%M:%SZ"), "close": close}) \
            .to_sql("ohlcv_1h", c, index=False)
    sent = tmp_path / "s.jsonl"
    sent.write_text("\n".join(json.dumps({"title": "Bitcoin news", "symbols": ["BTC/USD"], "published_at": (h + pd.Timedelta(minutes=30)).isoformat(),
                                          "score": float(v), "label": "neutral"}) for h, v in zip(hours, s)))
    t = ll.leadlag(ll.hourly_sentiment(sent), ll.hourly_returns(db)).query("coin == 'Tất cả'").set_index("lag_gio")
    assert t.loc[1, "pearson"] > 0.9 and abs(t.loc[0, "pearson"]) < 0.2


def test_keywords_detect_coins_in_untagged_news():
    m = lambda t: (npd.to_news_raw({"id": 1, "headline": t, "symbols": ["MSTR"]}) or {}).get("symbols")
    assert m("Bitcoin tops $100K as ETH lags") == ["BTC/USD", "ETH/USD"]
    assert m("Solana, Litecoin and Dogecoin ETFs filed") == ["DOGE/USD", "LTC/USD", "SOL/USD"]
    assert m("Musk's DOGE cuts federal jobs") is None  # DOGE = co quan chinh phu My
    assert m("Ethernet chipmaker beats estimates") is None and m("Sol Gel Technologies rises") is None


def test_read_labels_accepts_excel_semicolon(tmp_path):
    f = tmp_path / "l.csv"
    f.write_text('news_id;symbols;title;label\n1;BTC/USD;"Bitcoin; up";Positive \n', encoding="utf-8-sig")
    assert cmp.read_labels(f)[0]["label"] == "positive"


def test_niii4_doge_by_context_and_non_english_dropped():
    m = lambda t: (npd.to_news_raw({"id": 1, "headline": t, "symbols": []}) or {}).get("symbols")
    assert m("DOGE Price Surges 12% As Meme Coin Traders Pile In") == ["DOGE/USD"]
    assert m("Musk's DOGE cuts federal jobs") is None
    assert m("DOGE Layoffs Hit Federal Agencies, Crypto Markets Shrug") is None  # mo ho -> bo
    assert m("Bitcoin vượt mốc 100.000 USD lần đầu tiên") is None


def test_niii4_label_set_all_correct():
    import eval_news_filter as ev
    s = ev.main()
    assert s["moi"] == len(list(ev.csv.DictReader(ev.CASES.open(encoding="utf-8"))))


def test_niii4_sink_drops_same_title_within_24h(tmp_path):
    sink = npd.Sink(tmp_path / "n.jsonl", None)
    msg = lambda i, t, at: {"news_id": str(i), "title": t, "published_at": at}
    assert sink.put(msg(1, "Bitcoin Tops $100K", "2026-12-01T00:00:00Z"))
    assert not sink.put(msg(2, "Bitcoin tops $100K!", "2026-12-01T05:00:00Z"))
    assert sink.put(msg(3, "Bitcoin Tops $100K", "2026-12-03T00:00:00Z"))
    sink.close()
    assert sink.duplicates == 1 and npd.Sink(tmp_path / "n.jsonl", None).titles


def test_niii4_check_raw_counts_and_keeps_file(tmp_path):
    import eval_news_filter as ev
    rows = [("1", "Bitcoin Tops $100K", "2026-12-01T00:00:00Z"), ("2", "Bitcoin tops $100K!", "2026-12-01T05:00:00Z"),
            ("3", "Bitcoin sube a máximo", "2026-12-01T06:00:00Z"), ("4", "Whales Buy DOGE Coin", "2026-12-02T00:00:00Z")]
    f = tmp_path / "raw.jsonl"
    f.write_text("\n".join(ev.json.dumps({"news_id": i, "title": t, "published_at": a, "symbols": []}) for i, t, a in rows), encoding="utf-8")
    before = f.read_bytes()
    assert ev.check_raw(f) == (4, 1, 1, 1) and f.read_bytes() == before


def test_companies_sharing_a_ticker_are_not_coins():
    """35 trong 40 tin Litecoin cu la cua quy nha duong lao LTC Properties."""
    for t in ("LTC Properties Reports 2026 Third Quarter Results", "Huntington Raises Price Target on LTC Properties", "SOL S.p.A. Dividend Ex-Date",
              "Banca Akros Maintains 'Accumulate' Rating on SOL", "Voters in the City of Zug Approve Funding for ETH Learning Factory",
              "BP Reportedly Transfers BTC Pipeline Operations to SOCAR"):
        assert npd.match_coins(t) == [], t
    assert npd.match_coins("SOL Strategies Announces Board of Directors Update") == ["SOL/USD"]
    assert npd.match_coins("B. Riley Raises Price Target on Solana Company to $4") == ["SOL/USD"]
    assert npd.match_coins("BlackRock Transfers 3,625 BTC and 20,598 ETH to Coinbase") == ["BTC/USD", "ETH/USD"]
    # tin da luu bang luat cu: chi bo ten trung, giu ma do Alpaca gan
    assert npd.drop_lookalikes("LTC Properties Buys Bitcoin", ["BTC/USD", "LTC/USD"]) == ["BTC/USD"]
    assert npd.drop_lookalikes("Crypto rallies", ["ETH/USD"]) == ["ETH/USD"]


def test_broken_message_does_not_stop_the_stream():
    ok = {"news_id": "1", "title": "Bitcoin up"}
    values = [b"khong phai json", b"[]", b"null", b'{"news_id": "2"}', b'{"news_id": "3", "title": null}', json.dumps(ok).encode()]
    assert [r for r in map(snt.parse_raw, values) if r] == [ok]
