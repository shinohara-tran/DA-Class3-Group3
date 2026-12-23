"""Task III15: gop sentiment theo coin theo gio, do tuong quan voi loi suat cac gio lan can.

Dau vao: data/raw/news_sentiment.jsonl (sentiment.py --file) va data/history.sqlite (fetch_history.py).
    python part3/sentiment_leadlag.py

Quy uoc thoi gian (tranh nhin truoc tuong lai):
- Nen 1h co timestamp = gio bat dau. ret[h] = ln(close[h] / close[h-1h]), tuc loi suat trong khoang [h, h+1h).
- sent[h] = trung binh score cua cac tin dang trong [h, h+1h).
- Lag k: corr(sent[h], ret[h + k gio]). k = 1 la "tin gio nay, gia gio sau"; k = 0 la cung gio
  (tin co the dang sau khi gia da chay); k < 0 la gia di truoc tin.

Dau ra:
- data/processed/sentiment_hourly.csv: dac trung theo gio cho mo hinh du bao III17
- report/bang_3_6_leadlag.csv, report/hinh_3_4_leadlag.png
"""

import argparse
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).parent))
from news_producer import drop_lookalikes  # noqa: E402

LAGS = range(-3, 4)


def hourly_sentiment(sent_path: Path) -> pd.DataFrame:
    df = pd.read_json(sent_path, lines=True)
    df["symbols"] = [drop_lookalikes(t, s) for t, s in zip(df["title"], df["symbols"])]
    df = df[df["symbols"].str.len() > 0]
    df = df.explode("symbols").rename(columns={"symbols": "symbol"})
    df["hour"] = pd.to_datetime(df["published_at"], utc=True).dt.floor("h")
    g = df.groupby(["symbol", "hour"])
    return pd.DataFrame({
        "sent_mean": g["score"].mean(),
        "sent_count": g["score"].size(),
        "pos_share": g["label"].apply(lambda s: (s == "positive").mean()),
        "neg_share": g["label"].apply(lambda s: (s == "negative").mean()),
    }).reset_index()


def hourly_returns(db: Path) -> pd.DataFrame:
    with sqlite3.connect(db) as conn:
        bars = pd.read_sql("SELECT symbol, timestamp, close FROM ohlcv_1h", conn)
    bars["hour"] = pd.to_datetime(bars["timestamp"], utc=True)
    bars = bars.sort_values(["symbol", "hour"])
    prev = bars.groupby("symbol")[["hour", "close"]].shift(1)
    # Chi lay loi suat khi nen truoc dung la 1 gio truoc (bo qua gio thieu du lieu)
    ok = (bars["hour"] - prev["hour"]) == pd.Timedelta(hours=1)
    bars["ret"] = np.where(ok, np.log(bars["close"] / prev["close"]), np.nan)
    return bars[["symbol", "hour", "ret"]]


def leadlag(sent: pd.DataFrame, ret: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for k in LAGS:
        shifted = ret.assign(hour=ret["hour"] - pd.Timedelta(hours=k))  # ret[h+k] dat vao dong h
        m = sent.merge(shifted, on=["symbol", "hour"]).dropna(subset=["ret"])
        for sym, part in [("Tất cả", m), *m.groupby("symbol")]:
            if len(part) < 10:
                continue
            r, p = stats.pearsonr(part["sent_mean"], part["ret"])
            rho, p_s = stats.spearmanr(part["sent_mean"], part["ret"])
            rows.append({"coin": sym, "lag_gio": k, "n_gio": len(part), "pearson": round(r, 4),
                         "p_pearson": round(p, 4), "spearman": round(rho, 4), "p_spearman": round(p_s, 4)})
    return pd.DataFrame(rows)


def plot(table: pd.DataFrame, out: Path, min_hours: int = 200) -> None:
    """Spearman theo do tre, kem khoang tin cay 95% (bien doi Fisher). Chi ve coin du nhieu gio co tin."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    big = table.groupby("coin")["n_gio"].max()
    coins = ["Tất cả"] + [c for c in big.index if c != "Tất cả" and big[c] >= min_hours]
    fig, ax = plt.subplots(figsize=(8, 3.8), dpi=150)
    for i, c in enumerate(coins):
        t = table[table["coin"] == c]
        z, se = np.arctanh(t["spearman"]), 1 / np.sqrt(t["n_gio"] - 3)
        lo, hi = np.tanh(z - 1.96 * se), np.tanh(z + 1.96 * se)
        x = t["lag_gio"] + (i - (len(coins) - 1) / 2) * 0.18
        ax.errorbar(x, t["spearman"], yerr=[t["spearman"] - lo, hi - t["spearman"]], fmt="o", capsize=3,
                    color="black" if c == "Tất cả" else f"C{i}", label=f"{c} ({int(big[c])} giờ có tin)")
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_xticks(list(LAGS))
    ax.set_xlabel("Độ trễ k (giờ): tương quan giữa sentiment giờ h và lợi suất giờ h + k")
    ax.set_ylabel("Hệ số Spearman (KTC 95%)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sentiment", type=Path, default=Path("data/raw/news_sentiment.jsonl"))
    ap.add_argument("--db", type=Path, default=Path("data/history.sqlite"))
    args = ap.parse_args()

    sent = hourly_sentiment(args.sentiment)
    out = Path("data/processed/sentiment_hourly.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    sent.assign(hour=sent["hour"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")).to_csv(out, index=False)
    table = leadlag(sent, hourly_returns(args.db))
    table.to_csv("report/bang_3_6_leadlag.csv", index=False, encoding="utf-8-sig")
    plot(table, Path("report/hinh_3_4_leadlag.png"))
    print(f"{len(sent)} gio co tin -> {out}")
    print(table[table["coin"] == "Tất cả"].to_string(index=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
