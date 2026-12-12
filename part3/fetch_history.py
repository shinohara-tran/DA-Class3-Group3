"""Task III05: Tai du lieu lich su nen 1 gio cua 5 coin qua Alpaca REST
(01/2025 - 12/2026) va luu vao SQLite (data/history.sqlite) cho mo hinh du bao.

Cach chay:
    python part3/fetch_history.py
    python part3/fetch_history.py --start 2025-01-01T00:00:00Z --db data/history.sqlite
"""

import argparse
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from alpaca.data.historical import CryptoHistoricalDataClient
from alpaca.data.requests import CryptoBarsRequest
from alpaca.data.timeframe import TimeFrame
from dotenv import load_dotenv

COINS = ["BTC/USD", "ETH/USD", "SOL/USD", "LTC/USD", "DOGE/USD"]
DEFAULT_START = "2025-01-01T00:00:00Z"
DEFAULT_DB = Path("data/history.sqlite")


def parse_utc(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(timezone.utc)


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS ohlcv_1h (
            symbol      TEXT NOT NULL,
            timestamp   TEXT NOT NULL,
            open        REAL NOT NULL,
            high        REAL NOT NULL,
            low         REAL NOT NULL,
            close       REAL NOT NULL,
            volume      REAL NOT NULL,
            trade_count INTEGER,
            vwap        REAL,
            PRIMARY KEY (symbol, timestamp)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_ohlcv_1h_timestamp ON ohlcv_1h (timestamp)"
    )
    conn.commit()
    return conn


def fetch_and_store(
    client: CryptoHistoricalDataClient,
    conn: sqlite3.Connection,
    symbol: str,
    start_dt: datetime,
    end_dt: datetime,
) -> int:
    req = CryptoBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Hour,
        start=start_dt,
        end=end_dt,
    )
    bars = client.get_crypto_bars(req).data.get(symbol, [])
    rows = [
        (
            symbol,
            b.timestamp.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            float(b.open),
            float(b.high),
            float(b.low),
            float(b.close),
            float(b.volume),
            int(b.trade_count) if b.trade_count is not None else None,
            float(b.vwap) if b.vwap is not None else None,
        )
        for b in bars
    ]
    conn.executemany(
        """
        INSERT OR REPLACE INTO ohlcv_1h
            (symbol, timestamp, open, high, low, close, volume, trade_count, vwap)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    conn.commit()
    return len(rows)


def print_summary(conn: sqlite3.Connection, db_path: Path) -> None:
    print("\n=== TONG HOP DU LIEU TRONG SQLITE ===")
    cur = conn.execute(
        """
        SELECT
            symbol,
            COUNT(*) AS cnt,
            MIN(timestamp) AS min_ts,
            MAX(timestamp) AS max_ts,
            SUM(CASE WHEN open <= 0 OR high <= 0 OR low <= 0 OR close <= 0 THEN 1 ELSE 0 END) AS bad_price
        FROM ohlcv_1h
        GROUP BY symbol
        ORDER BY symbol
        """
    )
    total = 0
    for sym, cnt, min_ts, max_ts, bad_price in cur.fetchall():
        total += cnt
        print(
            f"{sym:<10} rows={cnt:<6} range={min_ts} -> {max_ts}  bad_price={bad_price}"
        )
    size_mb = db_path.stat().st_size / (1024 * 1024)
    print(f"Tong cong: {total} dong | Dung luong: {size_mb:.2f} MB ({db_path})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Tai lich su nen 1h 5 coin tu Alpaca")
    parser.add_argument("--start", default=DEFAULT_START, help="UTC ISO start")
    parser.add_argument("--end", default=None, help="UTC ISO end (mac dinh: hien tai)")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Duong dan file SQLite")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.getenv("ALPACA_API_KEY", "").strip()
    secret_key = os.getenv("ALPACA_SECRET_KEY", "").strip()

    client = (
        CryptoHistoricalDataClient(api_key, secret_key)
        if api_key and secret_key and not api_key.startswith("your_")
        else CryptoHistoricalDataClient()
    )

    start_dt = parse_utc(args.start)
    end_dt = parse_utc(args.end) if args.end else datetime.now(timezone.utc)
    db_path = Path(args.db)

    print(f"Tai nen 1h tu {start_dt.isoformat()} den {end_dt.isoformat()} -> {db_path}")
    conn = init_db(db_path)
    try:
        for sym in COINS:
            n = fetch_and_store(client, conn, sym, start_dt, end_dt)
            print(f"[OK] {sym:<10} da luu {n} nen 1h")
        print_summary(conn, db_path)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
