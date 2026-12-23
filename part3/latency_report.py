"""NIII-2: độ trễ nến của một lần chạy (live hoặc replay), cùng công thức với dashboard, ghi thêm vào CSV.

    python part3/latency_report.py --label "Replay x10" --since 2026-12-22T14:00:00Z
"""
import argparse
import csv
from collections import Counter
import math
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent / 'flink'))
from measure_latency import parse, read_all  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / 'report' / 'bang_3_8_niii2_do_tre.csv'


def lost(trades, bars):
    """Số lệnh Flink bỏ vì đến trễ: lệnh trong crypto.trades trừ lệnh đếm được trong nến 1s, theo (coin, giây)."""
    end = max((parse(t['timestamp']) for t in trades), default=0) - 4  # vài giây cuối: nến chưa kịp chốt, không phải bị bỏ
    sent = Counter((t['symbol'], int(parse(t['timestamp']))) for t in trades
                   if t['event_type'] == 'trade' and parse(t['timestamp']) < end)
    counted = {(b['symbol'], int(parse(b['window_start']))): b['trade_count'] for b in bars if b['window'] == '1s'}
    return sum(sent.values()), {k: n - counted.get(k, 0) for k, n in sent.items() if n > counted.get(k, 0)}


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--label', required=True)
    p.add_argument('--since', required=True, help='UTC ISO 8601: chỉ lấy nến có cửa sổ bắt đầu từ lúc này')
    p.add_argument('--threshold', type=float, default=5)
    args = p.parse_args()
    since, seen, broker = parse(args.since), {}, os.getenv('REDPANDA_BOOTSTRAP_SERVERS', 'localhost:19092')
    trades = read_all(broker, 'crypto.trades', since)  # đọc trước nến: lệnh nào ở đây cũng đã đủ giờ ra nến
    bars = read_all(broker, 'crypto.ohlcv', since)
    for arrived, bar in bars:
        if parse(bar['window_start']) >= since:
            seen.setdefault((bar['symbol'], bar['window'], bar['window_start']), arrived - parse(bar['window_end']))
    rows = []
    for window in ('1s', '5s', '1m'):
        late = sorted(v for k, v in seen.items() if k[1] == window)
        if late:
            rows.append({'lan_chay': args.label, 'khung': window, 'so_nen': len(late),
                         'p50_s': round(late[math.ceil(.5 * len(late)) - 1], 2),
                         'p95_s': round(late[math.ceil(.95 * len(late)) - 1], 2), 'max_s': round(late[-1], 2),
                         f'so_nen_tre_hon_{args.threshold:g}s': sum(v > args.threshold for v in late)})
    if not rows:
        sys.exit('Không có nến nào từ mốc --since')
    new = not OUT.exists()
    with open(OUT, 'a', encoding='utf-8-sig' if new else 'utf-8', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0], lineterminator='\n')
        if new:
            w.writeheader()
        w.writerows(rows)
    print(*rows, sep='\n')
    total, missing = lost([t for _, t in trades], [b for _, b in bars])
    print(f'Flink bỏ {sum(missing.values())}/{total} lệnh', missing or '')
