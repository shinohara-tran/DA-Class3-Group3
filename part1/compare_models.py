"""Task I07: chay lai 7 ten voi model da ngon ngu paraphrase-multilingual-MiniLM-L12-v2 va so sanh voi
all-MiniLM-L6-v2 (model cua I02-I06).

Ca 2 model deu chay bang sentence-transformers tren may de so sanh cung dieu kien (tung.json chua co tren repo).
Vector all-MiniLM-L6-v2 tinh tren may duoc doi chieu voi vector taubyte trong data/names/*.json (cosine > 0.98).

Chay tu goc repo:  python part1/compare_models.py
Dau ra (report/):
    bang_1_3_cosine_2_model.csv     cosine tung cap ten theo 2 model
    bang_1_4_ten_gan_nhat_2_model.csv  ten gan nhat cua tung thanh vien theo 2 model
    bang_1_5_co_dau_khong_dau.csv   cosine giua ten co dau va khong dau
    hinh_1_8_heatmap_2_model.png    2 heatmap canh nhau
"""

import json
import unicodedata
from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from scipy.stats import spearmanr
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "report"
NAMES_DIR = ROOT / "data" / "names"

MEMBERS = ["Trần Minh Hoàng", "Nguyễn Tiến Bình", "Nguyễn Đức Huy Hoàng", "Đinh Thanh Tùng"]
RANDOM3 = [d["name"] for d in json.loads((NAMES_DIR / "random3.json").read_text(encoding="utf-8"))]
NAMES = MEMBERS + RANDOM3
MODELS = {"MiniLM-L6 (EN)": "all-MiniLM-L6-v2", "Multilingual-L12": "paraphrase-multilingual-MiniLM-L12-v2"}


def strip_accents(s: str) -> str:
    s = s.replace("Đ", "D").replace("đ", "d")
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def main() -> None:
    assert len(NAMES) == 7, NAMES
    models = {k: SentenceTransformer(v) for k, v in MODELS.items()}
    emb = {k: m.encode(NAMES, normalize_embeddings=True) for k, m in models.items()}
    cos = {k: e @ e.T for k, e in emb.items()}

    # kiem tra: MiniLM-L6 tren may phai gan trung vector taubyte da luu (I02, I03); taubyte chay ban ONNX
    # luong tu hoa trong trinh duyet nen lech nhe (cosine ~0.99), khong trung tuyet doi
    saved = {json.loads(p.read_text(encoding="utf-8"))["name"]: json.loads(p.read_text(encoding="utf-8"))["embedding"]
             for p in NAMES_DIR.glob("*.json") if p.name != "random3.json"}
    saved |= {d["name"]: d["embedding"] for d in json.loads((NAMES_DIR / "random3.json").read_text(encoding="utf-8"))}
    for i, n in enumerate(NAMES):
        if n in saved:
            v = np.array(saved[n]) / np.linalg.norm(saved[n])
            sim = float(v @ emb["MiniLM-L6 (EN)"][i])
            print(f"  doi chieu taubyte {n}: cosine = {sim:.6f}")
            assert sim > 0.98, n

    k1, k2 = MODELS
    pairs = pd.DataFrame([{"Tên 1": NAMES[i], "Tên 2": NAMES[j], k1: cos[k1][i, j], k2: cos[k2][i, j]}
                          for i, j in combinations(range(7), 2)])
    pairs["Chênh lệch"] = pairs[k2] - pairs[k1]
    pairs = pairs.round(4)
    pairs.to_csv(REPORT / "bang_1_3_cosine_2_model.csv", index=False, encoding="utf-8-sig")
    rho = spearmanr(pairs[k1], pairs[k2]).statistic

    nearest = []
    for i, n in enumerate(MEMBERS):
        row = {"Thành viên": n}
        for k in MODELS:
            s = cos[k][i].copy()
            s[i] = -np.inf
            j = int(np.argmax(s))
            row[f"Gần nhất ({k})"] = f"{NAMES[j]} ({s[j]:.4f})"
        nearest.append(row)
    nearest = pd.DataFrame(nearest)
    nearest.to_csv(REPORT / "bang_1_4_ten_gan_nhat_2_model.csv", index=False, encoding="utf-8-sig")

    plain = [strip_accents(n) for n in NAMES]
    acc = pd.DataFrame({"Tên có dấu": NAMES, "Tên không dấu": plain}
                       | {k: [float(a @ b) for a, b in zip(emb[k], m.encode(plain, normalize_embeddings=True))]
                          for k, m in models.items()}).round(4)
    acc.to_csv(REPORT / "bang_1_5_co_dau_khong_dau.csv", index=False, encoding="utf-8-sig")

    fig, axes = plt.subplots(1, 2, figsize=(17, 7.2))
    for ax, k in zip(axes, MODELS):
        sns.heatmap(pd.DataFrame(cos[k], index=NAMES, columns=NAMES), annot=True, fmt=".2f", cmap="YlGnBu",
                    vmin=0, vmax=1, square=True, cbar=False, ax=ax)
        ax.set_title(f"{MODELS[k]}", fontsize=13, fontweight="bold")
        ax.tick_params(axis="x", rotation=35)
        plt.setp(ax.get_xticklabels(), ha="right")
    fig.suptitle("Ma trận cosine 7 tên theo 2 model", fontsize=14, fontweight="bold")
    fig.tight_layout()
    fig.savefig(REPORT / "hinh_1_8_heatmap_2_model.png", dpi=300, bbox_inches="tight")

    off = ~np.eye(7, dtype=bool)
    pd.set_option("display.width", 200)
    for k in MODELS:
        print(f"{k}: cosine trung binh ngoai duong cheo = {cos[k][off].mean():.4f}, "
              f"min = {cos[k][off].min():.4f}, max = {cos[k][off].max():.4f}")
    print(f"Spearman giua 2 model tren 21 cap: {rho:.4f}")
    print(nearest.to_string(index=False))
    print(acc.to_string(index=False))


if __name__ == "__main__":
    main()
