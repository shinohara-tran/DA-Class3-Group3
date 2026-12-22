"""NIII-4: so luat loc tin cu (chi tu khoa) voi luat moi (DOGE theo ngu canh + bo tin khong phai tieng Anh)
tren tap tieu de co nhan data/labels/news_filter_cases.csv.

    python part3/eval_news_filter.py
    python part3/eval_news_filter.py --raw data/raw/news_raw.jsonl   # chi doc: luat moi bo bao nhieu tin that
"""
import csv
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).parent))
import news_producer as npd  # noqa: E402

CASES = Path(__file__).resolve().parent.parent / "data" / "labels" / "news_filter_cases.csv"


def old_rule(title):
    return sorted(c for c, kw in npd.KEYWORDS.items() if kw.search(title))


def new_rule(title):
    return sorted(set(npd.match_coins(title))) if npd.is_english(title) else []


def check_raw(path):
    """Chay lai luat moi tren tin da luu (khong sua file goc)."""
    msgs = [json.loads(line) for line in Path(path).open(encoding="utf-8") if line.strip()]
    foreign = [m for m in msgs if not npd.is_english(m["title"])]
    dups = []
    with tempfile.TemporaryDirectory() as tmp:
        sink = npd.Sink(Path(tmp) / "kept.jsonl", None)
        for m in sorted(msgs, key=lambda m: m["published_at"] or ""):
            if m not in foreign and not sink.put(m):
                dups.append(m)
        sink.close()
    ticker_only = [m for m in msgs if npd.DOGE_TICKER.search(m["title"]) and not npd.KEYWORDS["DOGE/USD"].search(m["title"])]
    for name, group in (("co chu ngoai ASCII", foreign), ("trung tieu de trong 24h", dups), ("viet DOGE, khong viet Dogecoin", ticker_only)):
        print(f"\n{name}: {len(group)}/{len(msgs)}")
        for m in group[:15]:
            print("  ", m["published_at"], m["symbols"], m["title"])
    return len(msgs), len(foreign), len(dups), len(ticker_only)


def main():
    rows = list(csv.DictReader(CASES.open(encoding="utf-8")))
    score = {"cu": 0, "moi": 0}
    print(f"{'Loai':<22}{'Cu':<8}{'Moi':<8}Tieu de")
    for r in rows:
        want = sorted(r["expected"].split())
        ok = {"cu": old_rule(r["title"]) == want, "moi": new_rule(r["title"]) == want}
        for k in ok:
            score[k] += ok[k]
        print(f"{r['loai']:<22}{'dung' if ok['cu'] else 'SAI':<8}{'dung' if ok['moi'] else 'SAI':<8}{r['title']}")
    n = len(rows)
    print(f"\nDung hoan toan: luat cu {score['cu']}/{n}, luat moi {score['moi']}/{n}")
    return score


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--raw":
        check_raw(sys.argv[2])
    else:
        main()
