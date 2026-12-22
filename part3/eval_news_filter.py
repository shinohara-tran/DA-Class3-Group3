"""NIII-4: so luat loc tin cu (chi tu khoa) voi luat moi (DOGE theo ngu canh + bo tin khong phai tieng Anh)
tren tap tieu de co nhan data/labels/news_filter_cases.csv.

    python part3/eval_news_filter.py
"""
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import news_producer as npd  # noqa: E402

CASES = Path(__file__).resolve().parent.parent / "data" / "labels" / "news_filter_cases.csv"


def old_rule(title):
    return sorted(c for c, kw in npd.KEYWORDS.items() if kw.search(title))


def new_rule(title):
    return sorted(set(npd.match_coins(title))) if npd.is_english(title) else []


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
    main()
