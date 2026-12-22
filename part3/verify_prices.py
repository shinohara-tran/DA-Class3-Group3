"""Task NIII-1: Doi chieu gia nen 1m cua Flink (crypto.ohlcv) voi bar_1m cua Alpaca
va nguon gia ngoai (Coinbase Exchange USD).

Ho tro 2 nguon doc nen 1m cua Flink:
  - --source redpanda : Doc truc tiep topic `crypto.ohlcv` (window == "1m") tu Redpanda.
  - --source recording: Gom nen 1m tu file JSONL da ghi (cung thuat toan tumbling 1m cua
                        `part3/flink/flink_ohlcv.py`) de kiem tra nhanh khong can Docker.
  - --source auto     : Thu doc Redpanda truoc; neu khong ket noi duoc hoac rong thi tu dong
                        dung file recording (mac dinh: data/recordings/trades_24h.jsonl).

Cach chay:
    python part3/verify_prices.py --source auto
    python part3/verify_prices.py --source redpanda --idle 8
    python part3/verify_prices.py --source recording --trades data/recordings/trades_24h.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

COINS = ["BTC/USD", "ETH/USD", "SOL/USD", "LTC/USD", "DOGE/USD"]
COINBASE_PRODUCT = {sym: sym.replace("/", "-") for sym in COINS}
DEFAULT_TRADES = Path("data/recordings/trades_24h.jsonl")
DEFAULT_CSV = Path("report/bang_3_x_niii1_doi_chieu_gia.csv")
DEFAULT_JSON = Path("report/niii1_price_verify.json")


def parse_utc(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)


def fmt_min_utc(dt: datetime) -> str:
    dt_floor = dt.astimezone(timezone.utc).replace(second=0, microsecond=0)
    return dt_floor.strftime("%Y-%m-%dT%H:%M:%SZ")


def read_flink_1m_from_redpanda(
    bootstrap: str,
    topic: str = "crypto.ohlcv",
    idle_s: float = 6.0,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Doc cac nen window=='1m' do Flink phat ra topic crypto.ohlcv."""
    from confluent_kafka import Consumer

    consumer = Consumer(
        {
            "bootstrap.servers": bootstrap,
            "group.id": f"niii1-verify-{os.getpid()}",
            "auto.offset.reset": "earliest",
            "enable.auto.commit": False,
            "socket.timeout.ms": 3000,
        }
    )
    consumer.subscribe([topic])
    candles: dict[tuple[str, str], dict[str, Any]] = {}
    idle = 0.0
    try:
        while idle < idle_s:
            msg = consumer.poll(1.0)
            if msg is None or msg.error():
                idle += 1.0
                continue
            idle = 0.0
            try:
                row = json.loads(msg.value())
            except Exception:
                continue
            if row.get("window") != "1m":
                continue
            sym = row.get("symbol")
            ws = row.get("window_start")
            if sym in COINS and ws:
                candles[(sym, fmt_min_utc(parse_utc(ws)))] = {
                    "symbol": sym,
                    "window_start": fmt_min_utc(parse_utc(ws)),
                    "open": float(row["open"]),
                    "high": float(row["high"]),
                    "low": float(row["low"]),
                    "close": float(row["close"]),
                    "volume": float(row["volume"]),
                    "trade_count": int(row.get("trade_count", 0)),
                    "vwap": float(row["vwap"]) if row.get("vwap") is not None else None,
                }
    finally:
        consumer.close()
    return candles


def aggregate_1m_from_recording(
    trades_path: Path,
) -> tuple[dict[tuple[str, str], dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    """Gom nen 1m tu trade events dung logic tumbling window 1m cua flink_ohlcv.py,
    dong thoi trich cac bar_1m cua Alpaca co san trong file recording (neu co)."""
    trade_groups: dict[tuple[str, str], list[tuple[datetime, int, float, float]]] = defaultdict(list)
    recorded_bars: dict[tuple[str, str], dict[str, Any]] = {}

    with trades_path.open("r", encoding="utf-8") as f:
        for idx, line in enumerate(f):
            if not line.strip():
                continue
            e = json.loads(line)
            sym = e.get("symbol")
            if sym not in COINS:
                continue
            t = parse_utc(e["timestamp"])
            minute_key = fmt_min_utc(t)
            if e.get("event_type") == "trade":
                trade_groups[(sym, minute_key)].append(
                    (t, idx, float(e["price"]), float(e["size"]))
                )
            elif e.get("event_type") == "bar_1m":
                recorded_bars[(sym, minute_key)] = {
                    "symbol": sym,
                    "window_start": minute_key,
                    "close": float(e["price"]),
                    "volume": float(e.get("size", 0.0)),
                }

    flink_1m: dict[tuple[str, str], dict[str, Any]] = {}
    for (sym, minute_key), rows in trade_groups.items():
        rows.sort()
        vol = sum(r[3] for r in rows)
        flink_1m[(sym, minute_key)] = {
            "symbol": sym,
            "window_start": minute_key,
            "open": rows[0][2],
            "high": max(r[2] for r in rows),
            "low": min(r[2] for r in rows),
            "close": rows[-1][2],
            "volume": vol,
            "trade_count": len(rows),
            "vwap": (sum(r[2] * r[3] for r in rows) / vol) if vol > 0 else None,
        }
    return flink_1m, recorded_bars


def fetch_alpaca_1m_bars(
    symbols: list[str],
    start_dt: datetime,
    end_dt: datetime,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Lay nen 1m lich su chinh thuc tu Alpaca REST API."""
    from alpaca.data.historical import CryptoHistoricalDataClient
    from alpaca.data.requests import CryptoBarsRequest
    from alpaca.data.timeframe import TimeFrame

    api_key = os.getenv("ALPACA_API_KEY")
    secret_key = os.getenv("ALPACA_SECRET_KEY")
    client = CryptoHistoricalDataClient(api_key, secret_key)

    out: dict[tuple[str, str], dict[str, Any]] = {}
    for sym in symbols:
        req = CryptoBarsRequest(
            symbol_or_symbols=sym,
            timeframe=TimeFrame.Minute,
            start=start_dt,
            end=end_dt + timedelta(minutes=1),
        )
        bars = client.get_crypto_bars(req).data.get(sym, [])
        for b in bars:
            mk = fmt_min_utc(b.timestamp)
            out[(sym, mk)] = {
                "symbol": sym,
                "window_start": mk,
                "open": float(b.open),
                "high": float(b.high),
                "low": float(b.low),
                "close": float(b.close),
                "volume": float(b.volume),
                "trade_count": int(b.trade_count) if b.trade_count is not None else 0,
                "vwap": float(b.vwap) if b.vwap is not None else None,
            }
    return out


def fetch_coinbase_1m_bars(
    symbols: list[str],
    start_dt: datetime,
    end_dt: datetime,
    chunk_minutes: int = 240,
) -> dict[tuple[str, str], dict[str, Any]]:
    """Lay nen 1m (USD) tu Coinbase Exchange Public REST API.
    Moi request gioi han <= 300 nen nen chia cua so 240 phut/lan."""
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for sym in symbols:
        product = COINBASE_PRODUCT[sym]
        cur = start_dt.replace(second=0, microsecond=0)
        stop = end_dt.replace(second=0, microsecond=0) + timedelta(minutes=1)
        while cur < stop:
            nxt = min(cur + timedelta(minutes=chunk_minutes), stop)
            url = (
                f"https://api.exchange.coinbase.com/products/{product}/candles"
                f"?granularity=60"
                f"&start={cur.strftime('%Y-%m-%dT%H:%M:%SZ')}"
                f"&end={nxt.strftime('%Y-%m-%dT%H:%M:%SZ')}"
            )
            req = urllib.request.Request(
                url,
                headers={"User-Agent": "DA-Class3-Group3-NIII1/1.0"},
            )
            data = None
            for attempt in range(3):
                try:
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        data = json.loads(resp.read().decode("utf-8"))
                    break
                except (urllib.error.URLError, TimeoutError):
                    time.sleep(0.5 * (attempt + 1))
            if isinstance(data, list):
                # Coinbase format: [time, low, high, open, close, volume]
                for row in data:
                    ts_dt = datetime.fromtimestamp(int(row[0]), tz=timezone.utc)
                    mk = fmt_min_utc(ts_dt)
                    out[(sym, mk)] = {
                        "symbol": sym,
                        "window_start": mk,
                        "low": float(row[1]),
                        "high": float(row[2]),
                        "open": float(row[3]),
                        "close": float(row[4]),
                        "volume": float(row[5]),
                    }
            cur = nxt
            time.sleep(0.12)
    return out


def rel_diff_pct(a: float, b: float) -> float:
    if b == 0:
        return 0.0 if a == 0 else 100.0
    return abs(a - b) / abs(b) * 100.0


def summarize_diffs(
    diffs: list[float],
    tol_pct: float,
) -> dict[str, float | int | None]:
    if not diffs:
        return {
            "n_compared": 0,
            "n_within_tol": 0,
            "match_pct": None,
            "exact_match_pct": None,
            "median_diff_pct": None,
            "mean_diff_pct": None,
            "max_diff_pct": None,
        }
    n = len(diffs)
    within = sum(1 for d in diffs if d <= tol_pct)
    exact = sum(1 for d in diffs if d <= 1e-6)
    return {
        "n_compared": n,
        "n_within_tol": within,
        "match_pct": round(within / n * 100.0, 2),
        "exact_match_pct": round(exact / n * 100.0, 2),
        "median_diff_pct": round(statistics.median(diffs), 4),
        "mean_diff_pct": round(statistics.fmean(diffs), 4),
        "max_diff_pct": round(max(diffs), 4),
    }


def run_verification(
    source: str = "auto",
    trades_path: Path = DEFAULT_TRADES,
    bootstrap: str = "localhost:19092",
    idle_s: float = 6.0,
    tol_alpaca_pct: float = 0.1,
    tol_coinbase_pct: float = 0.5,
) -> dict[str, Any]:
    """Chay doi chieu toan dien: Flink 1m vs Alpaca bar_1m vs Coinbase 1m (USD)."""
    load_dotenv()
    actual_source = source
    flink_1m: dict[tuple[str, str], dict[str, Any]] = {}
    recorded_bars: dict[tuple[str, str], dict[str, Any]] = {}

    if source in ("redpanda", "auto"):
        try:
            flink_1m = read_flink_1m_from_redpanda(bootstrap=bootstrap, idle_s=idle_s)
            if flink_1m:
                actual_source = "redpanda"
        except Exception as exc:
            if source == "redpanda":
                raise RuntimeError(f"Khong doc duoc Redpanda ({bootstrap}): {exc}") from exc

    if not flink_1m:
        if not trades_path.exists():
            raise FileNotFoundError(f"Khong tim thay file recording: {trades_path}")
        flink_1m, recorded_bars = aggregate_1m_from_recording(trades_path)
        actual_source = f"recording ({trades_path.as_posix()})"

    if not flink_1m:
        raise RuntimeError("Khong co nen 1m nao de doi chieu.")

    all_times = [parse_utc(k[1]) for k in flink_1m]
    start_dt, end_dt = min(all_times), max(all_times)
    active_symbols = [s for s in COINS if any(k[0] == s for k in flink_1m)]

    print(
        f"[NIII-1] Nguon nen 1m Flink: {actual_source} | "
        f"{len(flink_1m)} nen | {fmt_min_utc(start_dt)} -> {fmt_min_utc(end_dt)}"
    )
    print("[NIII-1] Dang tai bar_1m tu Alpaca REST API...")
    alpaca_bars = fetch_alpaca_1m_bars(active_symbols, start_dt, end_dt)
    # Bo sung bar_1m trong file ghi neu REST thieu (hiem gap)
    for k, v in recorded_bars.items():
        alpaca_bars.setdefault(k, v)
    print(f"[NIII-1] Da tai {len(alpaca_bars)} nen bar_1m tu Alpaca.")

    print("[NIII-1] Dang tai nen 1m (USD) tu Coinbase Exchange REST API...")
    coinbase_bars = fetch_coinbase_1m_bars(active_symbols, start_dt, end_dt)
    print(f"[NIII-1] Da tai {len(coinbase_bars)} nen 1m tu Coinbase.")

    per_coin: list[dict[str, Any]] = []
    all_fa_diffs: list[float] = []
    all_fc_diffs: list[float] = []
    all_ac_diffs: list[float] = []
    worst_samples: list[dict[str, Any]] = []

    for sym in COINS:
        sym_keys = sorted(k for k in flink_1m if k[0] == sym)
        fa_diffs: list[float] = []
        fc_diffs: list[float] = []

        for key in sym_keys:
            f_bar = flink_1m[key]
            a_bar = alpaca_bars.get(key)
            c_bar = coinbase_bars.get(key)

            if a_bar is not None:
                d_fa = rel_diff_pct(f_bar["close"], a_bar["close"])
                fa_diffs.append(d_fa)
                all_fa_diffs.append(d_fa)
            if c_bar is not None:
                d_fc = rel_diff_pct(f_bar["close"], c_bar["close"])
                fc_diffs.append(d_fc)
                all_fc_diffs.append(d_fc)
                if d_fc > tol_coinbase_pct:
                    worst_samples.append(
                        {
                            "symbol": sym,
                            "window_start": key[1],
                            "flink_close": f_bar["close"],
                            "alpaca_close": a_bar["close"] if a_bar else None,
                            "coinbase_close": c_bar["close"],
                            "diff_coinbase_pct": round(d_fc, 4),
                            "trade_count": f_bar["trade_count"],
                        }
                    )

        # Doi chieu bo sung: toan bo Alpaca bar_1m vs Coinbase 1m trong cung khung 24h
        ac_diffs: list[float] = []
        for (s, mk), a_bar in alpaca_bars.items():
            if s != sym:
                continue
            c_bar = coinbase_bars.get((s, mk))
            if c_bar is not None:
                d_ac = rel_diff_pct(a_bar["close"], c_bar["close"])
                ac_diffs.append(d_ac)
                all_ac_diffs.append(d_ac)

        fa_stat = summarize_diffs(fa_diffs, tol_alpaca_pct)
        fc_stat = summarize_diffs(fc_diffs, tol_coinbase_pct)
        ac_stat = summarize_diffs(ac_diffs, tol_coinbase_pct)

        per_coin.append(
            {
                "symbol": sym,
                "n_flink_1m": len(sym_keys),
                "flink_vs_alpaca": fa_stat,
                "flink_vs_coinbase": fc_stat,
                "alpaca_vs_coinbase": ac_stat,
            }
        )

    overall = {
        "n_flink_1m": len(flink_1m),
        "flink_vs_alpaca": summarize_diffs(all_fa_diffs, tol_alpaca_pct),
        "flink_vs_coinbase": summarize_diffs(all_fc_diffs, tol_coinbase_pct),
        "alpaca_vs_coinbase": summarize_diffs(all_ac_diffs, tol_coinbase_pct),
    }
    worst_samples.sort(key=lambda r: r["diff_coinbase_pct"], reverse=True)

    return {
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": actual_source,
        "external_exchange": "Coinbase Exchange (USD)",
        "range_start_utc": fmt_min_utc(start_dt),
        "range_end_utc": fmt_min_utc(end_dt),
        "tolerances_pct": {
            "flink_vs_alpaca": tol_alpaca_pct,
            "flink_vs_coinbase": tol_coinbase_pct,
        },
        "per_coin": per_coin,
        "overall": overall,
        "outliers_over_coinbase_tol": worst_samples[:10],
    }


def export_outputs(result: dict[str, Any], csv_path: Path, json_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)

    with json_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    fieldnames = [
        "symbol",
        "n_flink_1m",
        "fa_n_compared",
        "fa_exact_match_pct",
        "fa_match_pct",
        "fa_median_diff_pct",
        "fa_max_diff_pct",
        "fc_n_compared",
        "fc_match_pct",
        "fc_median_diff_pct",
        "fc_max_diff_pct",
        "ac_n_compared",
        "ac_match_pct",
        "ac_median_diff_pct",
    ]
    rows_to_write = list(result["per_coin"]) + [
        {
            "symbol": "TONG_CONG",
            **result["overall"],
        }
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for item in rows_to_write:
            fa = item["flink_vs_alpaca"]
            fc = item["flink_vs_coinbase"]
            ac = item["alpaca_vs_coinbase"]
            writer.writerow(
                {
                    "symbol": item["symbol"],
                    "n_flink_1m": item["n_flink_1m"],
                    "fa_n_compared": fa["n_compared"],
                    "fa_exact_match_pct": fa["exact_match_pct"],
                    "fa_match_pct": fa["match_pct"],
                    "fa_median_diff_pct": fa["median_diff_pct"],
                    "fa_max_diff_pct": fa["max_diff_pct"],
                    "fc_n_compared": fc["n_compared"],
                    "fc_match_pct": fc["match_pct"],
                    "fc_median_diff_pct": fc["median_diff_pct"],
                    "fc_max_diff_pct": fc["max_diff_pct"],
                    "ac_n_compared": ac["n_compared"],
                    "ac_match_pct": ac["match_pct"],
                    "ac_median_diff_pct": ac["median_diff_pct"],
                }
            )


def print_report(result: dict[str, Any]) -> None:
    tol_a = result["tolerances_pct"]["flink_vs_alpaca"]
    tol_c = result["tolerances_pct"]["flink_vs_coinbase"]
    print("\n=== KET QUA DOI CHIEU GIA NEN 1M (NIII-1) ===")
    print(f"Nguon Flink : {result['source']}")
    print(f"Khoang gio  : {result['range_start_utc']} -> {result['range_end_utc']}")
    print(f"San ngoai   : {result['external_exchange']}")
    print(f"Nguong khop : Flink vs Alpaca <= {tol_a}% | Flink vs Coinbase <= {tol_c}%\n")

    header = (
        f"{'Coin':<10} {'Flink1m':>7} | "
        f"{'vs Alpaca (n)':>13} {'Khop%':>7} {'Med%':>7} | "
        f"{'vs Coinbase (n)':>15} {'Khop%':>7} {'Med%':>7} | "
        f"{'Alp vs CB (n)':>13} {'Khop%':>7}"
    )
    print(header)
    print("-" * len(header))
    for item in list(result["per_coin"]) + [{"symbol": "TONG_CONG", **result["overall"]}]:
        fa = item["flink_vs_alpaca"]
        fc = item["flink_vs_coinbase"]
        ac = item["alpaca_vs_coinbase"]
        fmt = lambda v: f"{v:.2f}%" if v is not None else "N/A"
        fmt4 = lambda v: f"{v:.4f}%" if v is not None else "N/A"
        print(
            f"{item['symbol']:<10} {item['n_flink_1m']:>7} | "
            f"{fa['n_compared']:>13} {fmt(fa['match_pct']):>7} {fmt4(fa['median_diff_pct']):>7} | "
            f"{fc['n_compared']:>15} {fmt(fc['match_pct']):>7} {fmt4(fc['median_diff_pct']):>7} | "
            f"{ac['n_compared']:>13} {fmt(ac['match_pct']):>7}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="NIII-1: Doi chieu gia nen 1m cua Flink voi Alpaca bar_1m va Coinbase USD"
    )
    parser.add_argument(
        "--source",
        choices=("auto", "redpanda", "recording"),
        default="auto",
        help="Nguon doc nen 1m cua Flink (mac dinh: auto)",
    )
    parser.add_argument(
        "--trades",
        default=str(DEFAULT_TRADES),
        help="File JSONL recording dung khi source=recording/auto",
    )
    parser.add_argument(
        "--bootstrap",
        default=os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092"),
        help="Dia chi Redpanda bootstrap server",
    )
    parser.add_argument("--idle", type=float, default=6.0, help="Thoi gian cho topic Redpanda (giay)")
    parser.add_argument(
        "--tol-alpaca",
        type=float,
        default=0.1,
        help="Nguong % lech toi da de tinh la khop voi Alpaca bar_1m (mac dinh: 0.1%)",
    )
    parser.add_argument(
        "--tol-coinbase",
        type=float,
        default=0.5,
        help="Nguong % lech toi da de tinh la khop voi Coinbase 1m (mac dinh: 0.5%)",
    )
    parser.add_argument("--csv-out", default=str(DEFAULT_CSV), help="Duong dan file CSV ket qua")
    parser.add_argument("--json-out", default=str(DEFAULT_JSON), help="Duong dan file JSON cho dashboard")
    args = parser.parse_args()

    result = run_verification(
        source=args.source,
        trades_path=Path(args.trades),
        bootstrap=args.bootstrap,
        idle_s=args.idle,
        tol_alpaca_pct=args.tol_alpaca,
        tol_coinbase_pct=args.tol_coinbase,
    )
    export_outputs(result, Path(args.csv_out), Path(args.json_out))
    print_report(result)
    print(f"\nDa luu CSV : {args.csv_out}")
    print(f"Da luu JSON: {args.json_out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
