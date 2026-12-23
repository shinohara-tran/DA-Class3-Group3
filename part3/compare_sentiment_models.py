"""Task III14: so FinBERT voi CryptoBERT tren 100 tieu de gan nhan tay.

Buoc 1, lay mau 100 tieu de (20 tin moi coin, seed 42) ra file de gan nhan:
    python part3/compare_sentiment_models.py --sample
Mo data/labels/sentiment_labels_100.csv, dien cot `label` bang positive / neutral / negative.

Buoc 2, cham 2 model va so voi nhan tay:
    python part3/compare_sentiment_models.py --evaluate
Ket qua: report/bang_3_4_so_sanh_finbert_cryptobert.csv va report/bang_3_5_ma_tran_nham_lan.csv
"""

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from news_producer import drop_lookalikes  # noqa: E402

RAW = Path("data/raw/news_raw.jsonl")
LABELS = Path("data/labels/sentiment_labels_100.csv")
MODELS = {"FinBERT": "ProsusAI/finbert", "CryptoBERT": "ElKulako/cryptobert"}
CLASSES = ["negative", "neutral", "positive"]
# CryptoBERT dung nhan Bearish / Neutral / Bullish
ALIAS = {"bearish": "negative", "bullish": "positive"}


def sample(raw_path: Path, out: Path, per_coin: int = 20, seed: int = 42) -> list[dict]:
    rows = [json.loads(l) for l in raw_path.open(encoding="utf-8") if l.strip()]
    by_coin = defaultdict(list)
    for r in rows:
        by_coin[r["symbols"][0]].append(r)
    rng = random.Random(seed)
    picked, seen = [], set()
    for coin in sorted(by_coin):
        pool = [r for r in by_coin[coin] if r["news_id"] not in seen]
        for r in rng.sample(pool, min(per_coin, len(pool))):
            seen.add(r["news_id"])
            picked.append({"news_id": r["news_id"], "symbols": " ".join(r["symbols"]), "title": r["title"], "label": ""})
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["news_id", "symbols", "title", "label"])
        w.writeheader()
        w.writerows(picked)
    return picked


def read_labels(path: Path) -> list[dict]:
    text = path.read_text(encoding="utf-8-sig")
    # Excel cai dat tieng Viet luu CSV bang dau ";" thay vi ","
    delim = ";" if text.split("\n", 1)[0].count(";") > text.split("\n", 1)[0].count(",") else ","
    rows = list(csv.DictReader(text.splitlines(), delimiter=delim))
    bad = [r["news_id"] for r in rows if r["label"].strip().lower() not in CLASSES]
    if bad:
        raise SystemExit(f"{len(bad)} dong chua gan nhan hop le (positive/neutral/negative), vi du: {bad[:5]}")
    for r in rows:
        r["label"] = r["label"].strip().lower()
    # Mau lay truoc khi sua bo loc co ca tin ve LTC Properties, SOL S.p.A...: khong phai tin crypto nen khong tinh diem
    return [r for r in rows if drop_lookalikes(r["title"], r["symbols"].split())]


def predict(model: str, titles: list[str]) -> list[str]:
    from transformers import pipeline
    clf = pipeline("text-classification", model=model, truncation=True, max_length=128)
    out = []
    for p in clf(titles, batch_size=32):
        lab = p["label"].lower()
        lab = ALIAS.get(lab, lab)
        assert lab in CLASSES, f"{model} tra nhan la: {p['label']}"
        out.append(lab)
    return out


def evaluate(rows: list[dict], preds: dict[str, list[str]]) -> tuple[list[list], list[list]]:
    from sklearn.metrics import accuracy_score, cohen_kappa_score, confusion_matrix, f1_score
    y = [r["label"] for r in rows]
    summary = [["Mô hình", "Accuracy", "Macro-F1", "Kappa với nhãn tay", "Số câu"]]
    matrix = [["Mô hình", "Nhãn tay \\ Dự đoán", *CLASSES]]
    for name, p in preds.items():
        summary.append([name, round(accuracy_score(y, p), 3), round(f1_score(y, p, average="macro", labels=CLASSES), 3),
                        round(cohen_kappa_score(y, p, labels=CLASSES), 3), len(y)])
        for cls, row in zip(CLASSES, confusion_matrix(y, p, labels=CLASSES)):
            matrix.append([name, cls, *row.tolist()])
    names = list(preds)
    if len(names) == 2:
        a, b = preds[names[0]], preds[names[1]]
        summary.append([f"{names[0]} so với {names[1]}", round(sum(x == z for x, z in zip(a, b)) / len(a), 3), "",
                        round(cohen_kappa_score(a, b, labels=CLASSES), 3), len(a)])
    return summary, matrix


def write_csv(path: Path, rows: list[list]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        csv.writer(f).writerows(rows)


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--sample", action="store_true")
    g.add_argument("--evaluate", action="store_true")
    args = ap.parse_args()
    if args.sample:
        picked = sample(RAW, LABELS)
        print(f"Da lay {len(picked)} tieu de vao {LABELS}. Dien cot label roi chay --evaluate.")
        return 0
    rows = read_labels(LABELS)
    titles = [r["title"] for r in rows]
    preds = {name: predict(m, titles) for name, m in MODELS.items()}
    summary, matrix = evaluate(rows, preds)
    write_csv(Path("report/bang_3_4_so_sanh_finbert_cryptobert.csv"), summary)
    write_csv(Path("report/bang_3_5_ma_tran_nham_lan.csv"), matrix)
    with LABELS.with_name("sentiment_labels_100_predictions.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["news_id", "title", "label", *preds])
        w.writerows([r["news_id"], r["title"], r["label"], *(preds[n][i] for n in preds)] for i, r in enumerate(rows))
    for row in summary:
        print(*row, sep=" | ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
