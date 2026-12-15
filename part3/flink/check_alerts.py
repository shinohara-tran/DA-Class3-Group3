"""Task III09: doi chieu canh bao Flink ghi vao crypto.alerts voi ban tinh doc lap bang Python.

Oracle doc lai toan bo nen trong crypto.ohlcv (da doi chieu o III08), voi moi (coin, khung) xep theo window_start,
tinh log-return giua 2 nen lien tiep, sigma = std mau cua N log-return truoc do, canh bao khi |z| > 3.

Cach chay (tren may host, sau khi flink_ohlcv.py va flink_alerts.py da chay xong du lieu):
    python part3/flink/check_alerts.py
Thoat ma 1 neu lech.
"""

import argparse
import math
import os
import statistics
import sys
from collections import defaultdict

from check_ohlcv import read_topic  # cung thu muc

N = 20
THRESHOLD = 3.0


def oracle(candles: list[dict]) -> dict:
    series = defaultdict(list)
    for c in candles:
        series[(c["symbol"], c["window"])].append(c)
    out = {}
    for (sym, win), rows in series.items():
        rows.sort(key=lambda c: c["window_start"])
        rets = []
        for prev, cur in zip(rows, rows[1:]):
            r = math.log(cur["close"] / prev["close"])
            if len(rets) >= N:
                sd = statistics.stdev(rets[-N:])
                if sd > 0 and abs(r / sd) > THRESHOLD:
                    out[(sym, win, cur["window_end"])] = {"price": cur["close"], "log_return": r,
                                                          "rolling_std": sd, "z_score": r / sd}
            rets.append(r)
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bootstrap", default=os.getenv("REDPANDA_BOOTSTRAP_SERVERS", "localhost:19092"))
    ap.add_argument("--idle", type=float, default=10)
    args = ap.parse_args()

    expected = oracle(read_topic(args.bootstrap, args.idle, "crypto.ohlcv"))
    got_rows = read_topic(args.bootstrap, args.idle, "crypto.alerts")

    got, bad = {}, []
    for a in got_rows:
        key = (a["symbol"], a["window"], a["timestamp"])
        if key in got:
            bad.append((key, "trung"))
        got[key] = a
        exp = expected.get(key)
        if exp is None:
            bad.append((key, f"oracle khong canh bao (z={a['z_score']:.2f})"))
            continue
        for f, v in exp.items():
            if not math.isclose(a[f], v, rel_tol=1e-6, abs_tol=1e-12):
                bad.append((key, f"{f}: flink={a[f]} oracle={v}"))
        want_dir = "spike_up" if a["z_score"] > 0 else "drop_down"
        if a["direction"] != want_dir or a["threshold"] != THRESHOLD or not a["message"].startswith(a["symbol"]):
            bad.append((key, f"direction/threshold/message sai: {a['direction']} {a['threshold']} {a['message']}"))
    missing = [k for k in expected if k not in got]

    print(f"Canh bao oracle: {len(expected)} | Flink: {len(got_rows)} | lech: {len(bad)} | thieu: {len(missing)}")
    for a in got_rows[:5]:
        print("  ", a["message"], "|", a["window"], a["timestamp"])
    for key, why in bad[:20]:
        print("  LECH", key, why)
    for key in missing[:20]:
        print("  THIEU", key, f"z={expected[key]['z_score']:.2f}")
    ok = not bad and not missing
    print("KET QUA:", "KHOP" if ok else "LECH")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
