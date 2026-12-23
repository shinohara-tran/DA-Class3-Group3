"""Task C02 + NI-1 (Tasks mới): App Streamlit Phần I — Embedding tên, chuẩn hóa & PCA 2D/3D.

Tính năng:
- NI-2: Chọn mô hình all-MiniLM-L6-v2 hoặc paraphrase-multilingual-MiniLM-L12-v2, so 2 mô hình trên tên nước ngoài.
- C02: Nhập một tên bất kỳ -> embed local bằng Xenova/all-MiniLM-L6-v2 (onnx/model_quantized.onnx,
  khớp vector Taubyte >= 0.999 trên 4 thành viên), tính Cosine với 4 thành viên và chấm lên PCA 2D/3D.
- NI-1: Xử lý tên bỏ dấu (gồm cả Đ->D), đảo thứ tự họ tên, viết tắt (VD: "Tran Minh Hoang",
  "Hoàng Trần Minh", "T. M. Hoàng") với tùy chọn chuẩn hóa cả hai phía và bảng so sánh trước/sau.

Chạy ứng dụng:
    streamlit run part1/app.py

- U05: giao diện mới, không gian 2D và 3D có đường nối tới hàng xóm thật (đo bằng cosine 384 chiều).
"""

import json
import re
import time
import unicodedata
from html import escape
from pathlib import Path
from urllib.parse import quote

import numpy as np
import onnxruntime as ort
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from huggingface_hub import hf_hub_download
from huggingface_hub.errors import LocalEntryNotFoundError
from sklearn.decomposition import PCA
from tokenizers import Tokenizer

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
NAMES_DIR = ROOT / "data" / "names"
MEMBER_FILES = ["hoang.json", "binh.json", "huy.json", "tung.json"]
MODEL_REPO = "Xenova/all-MiniLM-L6-v2"
MULTI_REPO = "Xenova/paraphrase-multilingual-MiniLM-L12-v2"
ONNX_FILE = "onnx/model_quantized.onnx"

NHOM_TV, NHOM_NN, NHOM_MOI = "Thành viên nhóm", "Tên ngẫu nhiên", "Tên vừa nhập"
MOI = "__moi__"  # lựa chọn "tên vừa nhập" trong danh sách đang xem
MUC, NEN, CHU, VANG, LEN, XUONG = "#14233B", "#1A2C48", "#C6D2E2", "#F4BF4F", "#3FD3A2", "#FF7F7A"
MAU = {NHOM_TV: "#8DBBFF", NHOM_NN: "#C9B8A6", NHOM_MOI: "#FFFFFF"}
SYMBOL = {NHOM_TV: "circle", NHOM_NN: "diamond", NHOM_MOI: "circle"}

NI1_CASES = [
    ("Bỏ dấu", "Tran Minh Hoang", "Trần Minh Hoàng"),
    ("Bỏ dấu (có Đ)", "Dinh Thanh Tung", "Đinh Thanh Tùng"),
    ("Bỏ dấu (có Đ)", "Nguyen Duc Huy Hoang", "Nguyễn Đức Huy Hoàng"),
    ("Bỏ dấu", "Nguyen Tien Binh", "Nguyễn Tiến Bình"),
    ("Đảo thứ tự", "Hoàng Trần Minh", "Trần Minh Hoàng"),
    ("Đảo thứ tự", "Bình Nguyễn Tiến", "Nguyễn Tiến Bình"),
    ("Viết tắt", "T. M. Hoàng", "Trần Minh Hoàng"),
    ("Viết tắt", "N. T. Bình", "Nguyễn Tiến Bình"),
]


# NI-4: tên dài nhất của nhóm 20 ký tự; > 60 gần như chắc là dán nhầm đoạn văn.
MAX_NAME_CHARS = 60
# Người lạ giống thành viên nhất: 0,625 (Đặng Quốc Khánh - Đinh Thanh Tùng); tên gõ sai thấp nhất: 0,704 (Đinh Thanh Tùg).
# shortcut: ngưỡng chọn trên 3 tên lạ và 8 tên gõ sai, cần đo lại khi đổi mô hình hoặc thêm thành viên.
MIN_MEMBER_COSINE = 0.65
MAX_TOKENS = 256  # max_seq_length của all-MiniLM-L6-v2 trong sentence-transformers

# NI-2: (loại, tên nhập, tên đúng trong danh sách). Danh sách = tên đúng + tên gây nhiễu + 7 tên của nhóm.
NI2_CASES = [
    ("Khác hệ chữ", "王伟", "Wang Wei"),
    ("Khác hệ chữ", "田中宏", "Tanaka Hiroshi"),
    ("Khác hệ chữ", "김민준", "Kim Min-jun"),
    ("Khác hệ chữ", "Иван Петров", "Ivan Petrov"),
    ("Khác hệ chữ", "محمد علي", "Muhammad Ali"),
    ("Khác hệ chữ", "राहुल शर्मा", "Rahul Sharma"),
    ("Chữ Latin", "Jon Smith", "John Smith"),
    ("Chữ Latin", "Hiroshi Tanaka", "Tanaka Hiroshi"),
    ("Chữ Latin", "Wei Wang", "Wang Wei"),
    ("Chữ Latin", "José García", "Jose Garcia"),
    ("Chữ Latin", "Jürgen Müller", "Juergen Mueller"),
]
NI2_DISTRACTORS = ["Wang Fang", "Suzuki Hiroshi", "Kim Seo-yeon", "Ivan Ivanov", "Will Smith", "Ali Hassan"]

NI4_JUNK_CASES = ["", "   ", "123456", "😀😀😀", "!!! ???", "Trần Minh Hoàng 😀", "Hoàng123", "Trần " * 40]

NI4_TYPO_CASES = [
    ("Sai thứ tự chữ", "Trần Mihn Hoàng", "Trần Minh Hoàng"),
    ("Thiếu 1 chữ", "Trần Minh Hoàg", "Trần Minh Hoàng"),
    ("Sai 1 chữ", "Trầm Minh Hoàng", "Trần Minh Hoàng"),
    ("Sai dấu thanh", "Tràn Minh Hoàng", "Trần Minh Hoàng"),
    ("Lặp từ", "Trần Minh Hoàng Hoàng", "Trần Minh Hoàng"),
    ("Thiếu 1 chữ", "Nguyễn Tiến Bìh", "Nguyễn Tiến Bình"),
    ("Thiếu 1 chữ", "Đinh Thanh Tùg", "Đinh Thanh Tùng"),
    ("Sai vị trí dấu", "Nguyễn Đức Huy Hòang", "Nguyễn Đức Huy Hoàng"),
]


def so(value, digits=4):
    """Số kiểu Việt Nam: 0,7215."""
    return f"{round(float(value), digits) + 0.0:.{digits}f}".replace(".", ",").replace("-", "−")


def short(name):
    """Hai từ cuối của tên cho nhãn trên hình: Trần Minh Hoàng -> Minh Hoàng."""
    text = " ".join(name.split()[-2:])
    return escape(text if len(text) <= 18 else text[:17] + "…")


def is_name_char(ch: str) -> bool:
    # Nguyên âm chữ Ấn Độ, Thái... là dấu kết hợp (Mn/Mc), isalpha() trả False; U+FE0F là đuôi của emoji.
    return ch.isalpha() or ch in " .-'・" or (unicodedata.category(ch) in ("Mn", "Mc") and ch != "\ufe0f")


def validate_name(text: str) -> tuple[str, list[str]]:
    """NI-4: kiểm tra tên trước khi embed. Trả (tên đã làm sạch, cảnh báo); lỗi chặn thì raise ValueError."""
    # Chữ có dấu gõ kiểu rời (macOS, chép từ PDF) nhìn giống hệt nhưng mô hình đa ngữ đọc thành chữ khác.
    s = " ".join(unicodedata.normalize("NFKC", text).replace("’", "'").replace("\u200b", " ").split())
    if not s:
        raise ValueError("Chưa nhập tên.")
    if not any(ch.isalpha() for ch in s):
        raise ValueError("Tên phải có chữ cái: đầu vào chỉ có số, ký hiệu hoặc emoji.")
    if len(s) > MAX_NAME_CHARS:
        raise ValueError(f"Tên dài {len(s)} ký tự, vượt {MAX_NAME_CHARS}: có thể đã dán nhầm một đoạn văn.")
    notes = []
    if any(ch.isdigit() for ch in s):
        notes.append("Tên có chữ số: đã bỏ các chữ số trước khi embed.")
    # Giữ chữ cái, khoảng trắng và . - ' (viết tắt, tên ghép); bỏ emoji và ký hiệu khác.
    if any(not (ch.isdigit() or is_name_char(ch)) for ch in s):
        notes.append("Đã bỏ emoji/ký hiệu không thuộc họ tên trước khi embed.")
    # Dấu câu thì thay bằng khoảng trắng: "Nguyễn,Văn A" không dính thành "NguyễnVăn A".
    cleaned = " ".join("".join(ch if is_name_char(ch) else " " if unicodedata.category(ch)[0] == "P" else "" for ch in s).split())
    return cleaned, notes


def normalize_name(
    text: str,
    strip_accents: bool = True,
    sort_tokens: bool = False,
) -> str:
    """Chuẩn hóa tên tiếng Việt: bỏ dấu (kể cả Đ/đ -> d), bỏ dấu chấm viết tắt, tùy chọn sắp xếp từ."""
    s = text.strip()
    if strip_accents:
        s = s.replace("Đ", "D").replace("đ", "d")
        s = unicodedata.normalize("NFKD", s)
        s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = s.lower()
    s = re.sub(r"[.,;:/\\_-]+", " ", s)
    tokens = s.split()
    if sort_tokens:
        tokens = sorted(tokens)
    return " ".join(tokens)


def fetch(repo, file):
    """Đã tải rồi thì dùng luôn bản trên máy, không hỏi lại mạng ở mỗi lần mở app."""
    try:
        return hf_hub_download(repo, file, local_files_only=True)
    except LocalEntryNotFoundError:
        return hf_hub_download(repo, file)


@st.cache_resource(show_spinner="Đang tải mô hình (ONNX local)...")
def load_embedder(repo: str = MODEL_REPO):
    import os
    folder = os.getenv("MINILM_DIR") if repo == MODEL_REPO else None
    tok_path, model_path = (str(Path(folder)/f) if folder else fetch(repo, f) for f in ("tokenizer.json", ONNX_FILE))
    tok = Tokenizer.from_file(tok_path)
    tok.no_padding()
    tok.enable_truncation(MAX_TOKENS)
    options = ort.SessionOptions()
    if repo == MODEL_REPO:
        # C02: mức tối ưu mặc định làm vector "Nguyễn Đức Huy Hoàng" lệch taubyte (cosine 0,9962); mức BASIC khớp cả 7 tên.
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    sess = ort.InferenceSession(model_path, options, providers=["CPUExecutionProvider"])
    return tok, sess


def unknown_tokens(text: str, repo: str) -> int:
    """NI-2: số token mô hình không có trong từ vựng ([UNK]), tức phần tên bị mất nghĩa."""
    return sum(t in ("[UNK]", "<unk>") for t in load_embedder(repo)[0].encode(text).tokens)


@st.cache_data(show_spinner=False, max_entries=2000)
def embed_text(text: str, repo: str = MODEL_REPO) -> tuple[np.ndarray, float]:
    tok, sess = load_embedder(repo)
    t0 = time.perf_counter()
    enc = tok.encode(text)
    ids = np.array([enc.ids], dtype=np.int64)
    mask = np.array([enc.attention_mask], dtype=np.int64)
    tt = np.array([enc.type_ids], dtype=np.int64)
    out = sess.run(
        None,
        {"input_ids": ids, "attention_mask": mask, "token_type_ids": tt},
    )[0]
    vec = out[0].mean(axis=0).astype(np.float64)
    norm = float(np.linalg.norm(vec))
    if norm > 0:
        vec /= norm
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return vec, elapsed_ms


@st.cache_data
def load_reference_records() -> list[dict]:
    records = []
    for fn in MEMBER_FILES:
        d = json.loads((NAMES_DIR / fn).read_text(encoding="utf-8"))
        records.append(
            {
                "name": d["name"],
                "group": NHOM_TV,
                "member": d.get("member", d["name"]),
                "embedding": np.array(d["embedding"], dtype=np.float64),
            }
        )
    random3 = json.loads((NAMES_DIR / "random3.json").read_text(encoding="utf-8"))
    for d in random3:
        records.append(
            {
                "name": d["name"],
                "group": NHOM_NN,
                "member": None,
                "embedding": np.array(d["embedding"], dtype=np.float64),
            }
        )
    return records


def cosine_sim(u: np.ndarray, v: np.ndarray) -> float:
    denom = float(np.linalg.norm(u) * np.linalg.norm(v))
    return float(np.dot(u, v) / denom) if denom > 0 else 0.0


def nearest3(dist):
    """3 chỉ số gần nhất của mỗi hàng, bỏ chính nó."""
    dist = dist.copy()
    np.fill_diagonal(dist, np.inf)
    return np.argsort(dist, axis=1, kind="stable")[:, :3]


def cosine_matrix(X):
    unit = X / np.linalg.norm(X, axis=1, keepdims=True).clip(min=1e-12)
    return unit @ unit.T


def map_neighbours(coords):
    # Khoảng cách trên hình là Euclid, còn không gian gốc dùng cosine.
    return nearest3(np.linalg.norm(coords[:, None] - coords[None, :], axis=2))


def project(X_ref, new_vec=None):
    """PCA khớp trên 7 tên gốc; tên mới chỉ được chiếu vào, không làm đổi trục. Trả (tọa độ, % phương sai)."""
    pca = PCA(n_components=3, random_state=42)
    coords = pca.fit_transform(X_ref)
    if new_vec is not None:
        coords = np.vstack([coords, pca.transform(new_vec.reshape(1, -1))])
    return coords, pca.explained_variance_ratio_ * 100.0


def fidelity(original, projected):
    """Số hàng xóm (trên 3) của mỗi tên còn đúng trên hình."""
    pairs = zip(nearest3(1 - cosine_matrix(original)), map_neighbours(projected))
    return np.array([len(set(a) & set(b)) for a, b in pairs])


def links(i, true3, shown3):
    """Đường nối từ tên đang xem: (chỉ số, loại) với loại là đúng | xa (gần thật, hình đẩy ra) | gan (hình kéo lại, thật ra không gần)."""
    true, shown = list(true3[i]), list(shown3[i])
    return ([(int(j), "dung" if j in shown else "xa") for j in true] + [(int(j), "gan") for j in shown if j not in true])


def label_offsets(P, texts, width):
    """Độ lệch (px) của từng nhãn so với điểm, sao cho nhãn không đè nhãn khác, không đè điểm và không ra ngoài khung.
    P tính bằng px, trục y hướng lên. Nhãn phải dời xa thì nối về điểm bằng đường dẫn."""
    P = np.asarray(P, float)
    n, ways = len(P), np.array([(0, 1), (0, -1), (1, 0), (-1, 0), (.8, .8), (-.8, .8), (.8, -.8), (-.8, -.8)])
    box = np.array([[4.6 * len(t) + 7, 13] for t in texts])  # nửa rộng, nửa cao
    mid = (P[:, 0].min() + P[:, 0].max()) / 2
    far = np.repeat([0, 20, 40, 64, 90], len(ways))
    # Mỗi nhãn có 40 chỗ để thử. Tính sẵn mọi cặp va chạm một lần, sau đó thử các thứ tự chỉ còn là cộng bảng.
    D = np.tile(ways, (5, 1)) * (box[:, None] + 13 + far[:, None])
    at = P[:, None] + D
    path = P[:, None, None] + D[:, :, None] * np.linspace(.1, .9, 9)[:, None]  # các điểm trên đường dẫn
    other = (np.linalg.norm(P[:, None] - P, axis=-1) > 4)[:, None]
    alone = 3 * ((np.abs(at[:, :, None] - P) < box[:, None, None] + 9).all(-1) & other).sum(-1)
    alone += ((np.linalg.norm(path[:, :, :, None] - P, axis=-1) < 7).any(2) & other).sum(-1)
    alone += 3 * (np.abs(at[..., 0] - mid) + box[:, :1] > width / 2)
    alone = alone * 100 + np.linalg.norm(D, axis=-1) * 1.6
    spot, size = at.reshape(-1, 2), np.repeat(box, len(far), axis=0)
    clash = 2. * (np.abs(spot[:, None] - spot) < size[:, None] + size).all(-1)
    clash += (np.abs(path.reshape(-1, 9, 1, 2) - spot) < size).all(-1).any(1)
    clash = 100 * clash.T.reshape(n, len(far), n, len(far))  # [nhãn đã đặt, chỗ của nó, nhãn đang đặt, chỗ thử]

    # Thứ tự đặt nhãn quyết định kết quả ở cụm đông, nên thử vài thứ tự rồi lấy cái ít đè nhất.
    rng = np.random.default_rng(0)
    orders = np.array([range(n), *(rng.permutation(n) for _ in range(80))])
    cost, total, spots, row = np.repeat(alone[None], len(orders), axis=0), np.zeros(len(orders)), np.zeros(orders.shape, int), np.arange(len(orders))
    for k in orders.T:
        here = cost[row, k]
        pick = here.argmin(1)
        total += here[row, pick]
        spots[row, k] = pick
        cost += clash[k, pick]
    best = D[np.arange(n), spots[total.argmin()]]
    return [(float(dx), float(-dy)) for dx, dy in best]


def name_tags(points, names, i, offsets, **where):
    return [dict(**dict(zip("xyz", map(float, p))), text=f"<b>{short(n)}</b>", ax=dx, ay=dy, font=dict(size=14, color=VANG if k == i else "#fff"),
                 showarrow=True, arrowhead=0, arrowwidth=1, arrowcolor="#7F93B2", standoff=8, bgcolor="rgba(20,35,59,.82)", borderpad=2, **where)
            for k, (p, n, (dx, dy)) in enumerate(zip(points, names, offsets))]


NET = {"dung": (LEN, "solid", 6), "xa": (VANG, "dash", 5), "gan": (XUONG, "dash", 5)}


GOC = -.72  # góc nhìn ban đầu quanh trục đứng


def eye(t):
    return dict(eye=dict(x=1.85 * np.cos(t), y=1.85 * np.sin(t), z=.72), center=dict(x=0, y=0, z=-.12))


def seen_from(C, t):
    """Tọa độ gần đúng trên màn hình khi nhìn từ góc t, để đặt nhãn 3D không đè nhau."""
    look = np.array([np.cos(t) * 1.85, np.sin(t) * 1.85, .72])
    look /= np.linalg.norm(look)
    side = np.array([-np.sin(t), np.cos(t), 0])
    return np.column_stack([C @ side, C @ np.cross(look, side)])


def draw_3d(names, groups, C, i, net, sims, var):
    lo, hi = C.min(axis=0), C.max(axis=0)
    pad = (hi - lo).max() * .1
    lo, hi = lo - pad, hi + pad
    fig = go.Figure()
    # Cọc và bóng trên mặt sàn giúp nhận ra điểm nào cao, điểm nào ở xa.
    x, y, z = [], [], []
    for p in C:
        x += [p[0], p[0], None]; y += [p[1], p[1], None]; z += [p[2], lo[2], None]
    fig.add_trace(go.Scatter3d(x=x, y=y, z=z, mode="lines", line=dict(color="#4A6186", width=2), hoverinfo="skip"))
    fig.add_trace(go.Scatter3d(x=C[:, 0], y=C[:, 1], z=[lo[2]] * len(C), mode="markers", marker=dict(size=5, color="#4A6186"), hoverinfo="skip"))
    # Ba trục kẻ từ góc sàn xa nhất, nhãn đi theo khi xoay.
    goc = np.array([lo[0], hi[1], lo[2]]) + pad * np.array([.15, -.15, .15])  # nhích khỏi vách để nét không bị vách che
    ten_truc = []
    for k, step in enumerate(np.diag([1, -1, 1]) * (hi - lo) * .97):
        x, y, z = zip(goc, goc + step)
        fig.add_trace(go.Scatter3d(x=x, y=y, z=z, mode="lines", line=dict(color="#8FA6C8", width=4), hoverinfo="skip"))
        ten_truc.append(dict(zip("xyz", goc + step * .94), text=f"PC{k+1} ({so(var[k], 2)}%)", showarrow=False, font=dict(size=13, color=CHU),
                             xshift=(0, 0, -58)[k], yshift=(-18, -18, 0)[k]))
    for j, kind in net:
        color, dash, width = NET[kind]
        fig.add_trace(go.Scatter3d(x=C[[i, j], 0], y=C[[i, j], 1], z=C[[i, j], 2], mode="lines", line=dict(color=color, width=width, dash=dash), hoverinfo="skip"))
    fig.add_trace(go.Scatter3d(
        x=C[:, 0], y=C[:, 1], z=C[:, 2], mode="markers", name="Tên",
        marker=dict(opacity=1, size=[(20 if k == i else 15) * (1 if SYMBOL[g] == "circle" else .6) for k, g in enumerate(groups)], symbol=[SYMBOL[g] for g in groups],
                    color=[VANG if k == i else MAU[g] for k, g in enumerate(groups)], line=dict(color=MUC, width=1)),
        customdata=[[escape(n), so(s)] for n, s in zip(names, sims)],
        hovertemplate="<b>%{customdata[0]}</b><br>Cosine với tên đang xem %{customdata[1]}<br>PC1 %{x:.3f}  PC2 %{y:.3f}  PC3 %{z:.3f}<extra></extra>"))
    axis = lambda k: dict(title=dict(text=""), range=[lo[k], hi[k]], showticklabels=False, gridcolor="#33476A",
                          backgroundcolor="#1F3352", showbackground=True, zeroline=False, showspikes=False)
    # Xoay tới đâu nhãn dời chỗ tới đó: cứ 1/9 vòng tính lại vị trí một lần để nhãn không đè nhau.
    PX = 297 / float((hi - lo).prod()) ** (1 / 3)  # số px cho một đơn vị PCA; Plotly chuẩn hóa hộp 3D theo thể tích
    tags = lambda t: ten_truc + name_tags(C, names, i, label_offsets(seen_from(C, t) * PX, [short(n) for n in names], 520))
    vong = 2 * np.pi / 90
    fig.frames = [go.Frame(layout=dict(scene=dict(camera=eye(GOC + k * vong)) | (dict(annotations=tags(GOC + (k + 5) * vong if k < 90 else GOC)) if k % 10 == 0 else {}))) for k in range(1, 91)]
    fig.update_layout(
        height=520, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor=NEN, showlegend=False, font=dict(family="Archivo, sans-serif", color=CHU, size=14),
        uirevision="3d", separators=",.", hoverlabel=dict(bgcolor="#fff", font=dict(color=MUC, size=14)),
        # aspectmode data: ba trục cùng tỷ lệ, khoảng cách nhìn thấy đúng bằng khoảng cách PCA.
        scene=dict(aspectmode="data", bgcolor=NEN, xaxis=axis(0), yaxis=axis(1), zaxis=axis(2), camera=eye(GOC), dragmode="turntable",
                   annotations=tags(GOC)),
        updatemenus=[dict(type="buttons", direction="left", x=0, y=1, xanchor="left", yanchor="top", showactive=False, bgcolor="#fff", bordercolor="#fff",
                          font=dict(color=MUC, size=14), pad=dict(l=0, t=0), buttons=[
                              dict(label="<b>Xoay một vòng</b>", method="animate", args=[None, dict(frame=dict(duration=60, redraw=True), transition=dict(duration=0), fromcurrent=False, mode="immediate")]),
                              dict(label="<b>Dừng</b>", method="animate", args=[[None], dict(frame=dict(duration=0, redraw=False), mode="immediate")])])])
    return fig


def draw_2d(names, groups, C, i, net, sims, var):
    fig = go.Figure()
    for j, kind in net:
        color, dash, _ = NET[kind]
        fig.add_trace(go.Scatter(x=C[[i, j], 0], y=C[[i, j], 1], mode="lines", line=dict(color=color, width=3, dash=dash), hoverinfo="skip"))
    fig.add_trace(go.Scatter(
        x=C[:, 0], y=C[:, 1], mode="markers", name="Tên",
        marker=dict(opacity=1, size=[21 if k == i else 15 for k in range(len(names))], symbol=[SYMBOL[g] for g in groups],
                    color=[VANG if k == i else MAU[g] for k, g in enumerate(groups)], line=dict(color=MUC, width=2)),
        customdata=[[escape(n), so(s)] for n, s in zip(names, sims)],
        hovertemplate="<b>%{customdata[0]}</b><br>Cosine với tên đang xem %{customdata[1]}<br>PC1 %{x:.3f}  PC2 %{y:.3f}<extra></extra>"))
    lo, hi = C[:, :2].min(axis=0), C[:, :2].max(axis=0)
    # Khung vẽ khoảng 320 x 466 px. Phạm vi trục lấp vừa khung mà vẫn cùng tỷ lệ, để khoảng cách trên hình không bị méo.
    khung = np.array([160, 233])
    px = (khung / ((hi - lo) / 2 + (hi - lo).max() * np.array([.29, .12]))).min()  # số px cho một đơn vị PCA
    mid, half = (lo + hi) / 2, khung / px
    axis = lambda k: dict(title=dict(text=f"PC{k+1} ({so(var[k], 2)}%)", font=dict(size=14), standoff=6), gridcolor="#33476A", zeroline=False, dtick=.25, tickformat=".2f", constrain="domain", range=[mid[k] - half[k], mid[k] + half[k]])
    fig.update_layout(height=520, margin=dict(l=62, r=6, t=6, b=48), paper_bgcolor=NEN, plot_bgcolor=NEN, showlegend=False, separators=",.",
                      font=dict(family="Archivo, sans-serif", color=CHU, size=13), hoverlabel=dict(bgcolor="#fff", font=dict(color=MUC, size=14)), dragmode="pan", uirevision="2d",
                      annotations=name_tags(C[:, :2], names, i, label_offsets(C[:, :2] * px, [short(n) for n in names], 310)),
                      xaxis=axis(0), yaxis=axis(1) | dict(scaleanchor="x", scaleratio=1))
    return fig


@st.cache_data(show_spinner=False)
def build_taubyte_check_df() -> pd.DataFrame:
    rows = []
    for r in load_reference_records():
        v_loc, _ = embed_text(r["name"])
        cos = cosine_sim(r["embedding"], v_loc)
        max_diff = float(np.max(np.abs(r["embedding"] - v_loc)))
        rows.append(
            {
                "Họ và tên": r["name"],
                "Nhóm": r["group"],
                "Cosine (Local vs Taubyte)": round(cos, 6),
                "Sai lệch lớn nhất": max_diff,
            }
        )
    return pd.DataFrame(rows)


@st.cache_data(show_spinner=False)
def build_ni1_benchmark_df() -> pd.DataFrame:
    rows = []
    for case_type, variant, original in NI1_CASES:
        v_var_raw, _ = embed_text(variant)
        v_orig_raw, _ = embed_text(original)
        cos_raw = cosine_sim(v_var_raw, v_orig_raw)

        var_noacc = normalize_name(variant, strip_accents=True, sort_tokens=False)
        orig_noacc = normalize_name(original, strip_accents=True, sort_tokens=False)
        v_var_noacc, _ = embed_text(var_noacc)
        v_orig_noacc, _ = embed_text(orig_noacc)
        cos_noacc = cosine_sim(v_var_noacc, v_orig_noacc)

        var_full = normalize_name(variant, strip_accents=True, sort_tokens=True)
        orig_full = normalize_name(original, strip_accents=True, sort_tokens=True)
        v_var_full, _ = embed_text(var_full)
        v_orig_full, _ = embed_text(orig_full)
        cos_full = cosine_sim(v_var_full, v_orig_full)

        rows.append(
            {
                "Loại biến thể": case_type,
                "Tên nhập vào": variant,
                "Tên gốc": original,
                "Trước chuẩn hóa": round(cos_raw, 4),
                "Sau bỏ dấu (Đ→D)": round(cos_noacc, 4),
                "Sau bỏ dấu + sắp từ": round(cos_full, 4),
                "Chênh lệch (Δ)": round(cos_full - cos_raw, 4),
            }
        )
    return pd.DataFrame(rows)


@st.cache_data(show_spinner=False)
def build_ni2_df() -> pd.DataFrame:
    """Mỗi mô hình xếp tên đúng thứ mấy trong danh sách, và chọn ai là gần nhất."""
    gallery = list(dict.fromkeys([c for _, _, c in NI2_CASES] + NI2_DISTRACTORS
                                 + [r["name"] for r in load_reference_records()]))
    ref = {repo: np.vstack([embed_text(n, repo)[0] for n in gallery]) for repo in (MODEL_REPO, MULTI_REPO)}
    rows = []
    for case_type, query, correct in NI2_CASES:
        row = {"Loại": case_type, "Tên nhập": query, "Tên đúng": correct}
        for label, repo in (("L6", MODEL_REPO), ("đa ngữ", MULTI_REPO)):
            sims = ref[repo] @ embed_text(query, repo)[0]
            best = int(np.argmax(sims))
            target = sims[gallery.index(correct)]
            row[f"Gần nhất ({label})"] = f"{gallery[best]} ({sims[best]:.4f})"
            row[f"Cosine tên đúng ({label})"] = round(float(target), 4)
            row[f"Hạng tên đúng ({label})"] = int((sims > target).sum()) + 1
        row["Token [UNK] (L6)"] = unknown_tokens(query, MODEL_REPO)
        rows.append(row)
    df = pd.DataFrame(rows)
    first = ["Loại", "Tên nhập", "Tên đúng", "Hạng tên đúng (L6)", "Hạng tên đúng (đa ngữ)"]
    return df[first + [c for c in df.columns if c not in first]]


def build_ni4_junk_df() -> pd.DataFrame:
    rows = []
    for raw in NI4_JUNK_CASES:
        shown = raw if len(raw) <= 40 else raw[:37] + "..."
        try:
            cleaned, notes = validate_name(raw)
            rows.append({"Đầu vào": repr(shown), "Kết quả": "Cho embed", "Tên đưa vào mô hình": cleaned,
                         "Thông báo": " ".join(notes) or "—"})
        except ValueError as exc:
            rows.append({"Đầu vào": repr(shown), "Kết quả": "Chặn", "Tên đưa vào mô hình": "—",
                         "Thông báo": str(exc)})
    return pd.DataFrame(rows)


@st.cache_data(show_spinner=False)
def build_ni4_typo_df(_members: list[dict]) -> pd.DataFrame:
    rows = []
    for case_type, typo, correct in NI4_TYPO_CASES:
        v, _ = embed_text(typo)
        sims = sorted(((cosine_sim(v, m["embedding"]), m["name"]) for m in _members), reverse=True)
        rows.append({
            "Loại lỗi": case_type,
            "Tên gõ sai": typo,
            "Tên đúng": correct,
            "Cosine với tên đúng": round(cosine_sim(v, embed_text(correct)[0]), 4),
            "Thành viên gần nhất": sims[0][1],
            "Khớp đúng người": "Có" if sims[0][1] == correct else "Không",
            "Cách biệt với người thứ 2": round(sims[0][0] - sims[1][0], 4),
        })
    return pd.DataFrame(rows)


def bar(value, before=None):
    mark = f'<u style="left:{max(0, before)*100:.1f}%"></u>' if before is not None else ""
    return f'<i style="width:{max(0, value)*100:.1f}%"></i>{mark}'


def strip(values, limit, up, down):
    """384 số thành ảnh 48 x 8 ô: màu đậm là giá trị lớn, hai màu cho dương và âm."""
    cells = "".join(f'<rect x="{k % 48}" y="{k // 48}" width="1.02" height="1.02" fill="{up if v >= 0 else down}" fill-opacity="{min(1, abs(v) / limit):.2f}"/>'
                    for k, v in enumerate(values))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 8" preserveAspectRatio="none"><rect width="48" height="8" fill="#fff"/>{cells}</svg>'
    return "data:image/svg+xml," + quote(svg)


def matrix_html(names, S, i, best):
    def cell(r, c):
        v = S[r, c]
        t = min(1, max(0, (v - .3) / .7))
        ramp = [(237, 241, 245), (94, 143, 214), (20, 35, 59)]
        k, f = (0, t / .6) if t < .6 else (1, (t - .6) / .4)
        rgb = [round(a + (b - a) * f) for a, b in zip(ramp[k], ramp[k + 1])]
        mark = ' class="x"' if (r, c) == (i, best) else ""
        return f'<td{mark} style="background:rgb({rgb[0]},{rgb[1]},{rgb[2]});color:{"#fff" if t > .68 else MUC}">{so(v)}</td>'
    head = "".join(f"<th>{short(n)}</th>" for n in names)
    rows = "".join(f'<tr class="{"chon" if r == i else ""}"><th>{short(n)}</th>{"".join(cell(r, c) for c in range(len(names)))}</tr>' for r, n in enumerate(names))
    return f'<div class="mt"><table><tr><th></th>{head}</tr>{rows}</table></div>'


def case_ni1():
    df = build_ni1_benchmark_df()
    after, before = (df["Sau bỏ dấu + sắp từ"] >= .9999).sum(), (df["Trước chuẩn hóa"] >= .9999).sum()
    rows = "".join(f'''<tr><td>{escape(r["Tên nhập vào"])}<small>{r["Loại biến thể"]}, tên gốc {escape(r["Tên gốc"])}</small></td>
        <td><div class="doan">{bar(r["Sau bỏ dấu + sắp từ"], r["Trước chuẩn hóa"])}</div></td><td>{so(r["Trước chuẩn hóa"])}</td><td>{so(r["Sau bỏ dấu (Đ→D)"])}</td><td>{so(r["Sau bỏ dấu + sắp từ"])}</td></tr>''' for r in df.to_dict("records"))
    return f'''<b>{after}/{len(df)}</b><p>cách viết khác khớp hoàn toàn với tên gốc sau khi bỏ dấu và sắp lại từ. Trước đó chỉ {before}/{len(df)}.</p>
        <p>Tên viết tắt vẫn thấp vì mất hẳn chữ, chuẩn hóa không cứu được.</p>''', \
        f'<tr><th>Tên nhập vào</th><th>Vạch đỏ là trước khi chuẩn hóa</th><th>Trước</th><th>Bỏ dấu</th><th>Bỏ dấu, sắp từ</th></tr>{rows}'


def case_ni2():
    df = build_ni2_df()
    top = lambda kind, label: f'{(df[df["Loại"] == kind][f"Hạng tên đúng ({label})"] == 1).sum()}/{(df["Loại"] == kind).sum()}'
    rank = lambda v: f'<span class="ket {"xanh" if v == 1 else "do"}">Hạng {v}</span>'
    near = lambda text: escape(text).replace(".", ",")
    rows = "".join(f'''<tr><td>{escape(r["Tên nhập"])}<small>{r["Loại"]}, tên đúng {escape(r["Tên đúng"])}</small></td>
        <td>{rank(r["Hạng tên đúng (L6)"])}<small>Gần nhất: {near(r["Gần nhất (L6)"])}</small></td><td>{rank(r["Hạng tên đúng (đa ngữ)"])}<small>Gần nhất: {near(r["Gần nhất (đa ngữ)"])}</small></td></tr>''' for r in df.to_dict("records"))
    return f'''<b>{top("Khác hệ chữ", "đa ngữ")}</b><p>tên khác hệ chữ được mô hình đa ngữ xếp đúng hạng 1. Mô hình tiếng Anh chỉ {top("Khác hệ chữ", "L6")}.</p>
        <p>Với tên chữ Latin, mô hình tiếng Anh đúng {top("Chữ Latin", "L6")}, đa ngữ {top("Chữ Latin", "đa ngữ")}.</p>''', \
        f"<tr><th>Tên nhập vào</th><th>all-MiniLM-L6-v2</th><th>Đa ngữ L12-v2</th></tr>{rows}"


def case_ni3():
    """Hình 2D, 3D giữ đúng bao nhiêu hàng xóm, tính trên 7 tên gốc."""
    records = load_reference_records()
    X = np.vstack([r["embedding"] for r in records])
    C, var = project(X)
    keep = {d: fidelity(X, C[:, :d]) for d in (2, 3)}
    chip = lambda v: f'<span class="ket {"xanh" if v == 3 else "vang" if v == 2 else "do"}">{v}/3</span>'
    rows = "".join(f'<tr><td>{escape(r["name"])}<small>{r["group"]}</small></td><td>{chip(a)}</td><td>{chip(b)}</td></tr>' for r, a, b in zip(records, keep[2], keep[3]))
    return f'''<b>{keep[3].sum()}/21</b><p>vị trí hàng xóm còn đúng trên hình 3D, hình 2D còn {keep[2].sum()}/21. Mỗi tên xét 3 hàng xóm gần nhất.</p>
        <p>3D giữ {so(var.sum(), 2)}% phương sai, 2D giữ {so(var[:2].sum(), 2)}%. Vì vậy app luôn xếp hạng theo cosine 384 chiều, hình chỉ để nhìn.</p>''', \
        f"<tr><th>7 tên gốc</th><th>Hàng xóm đúng trên 2D</th><th>Hàng xóm đúng trên 3D</th></tr>{rows}"


def case_typo():
    df = build_ni4_typo_df(load_reference_records()[:len(MEMBER_FILES)])
    ok = (df["Khớp đúng người"] == "Có").sum()
    low = df.loc[df["Cosine với tên đúng"].idxmin()]
    rows = "".join(f'''<tr><td>{escape(r["Tên gõ sai"])}<small>{r["Loại lỗi"]}, tên đúng {escape(r["Tên đúng"])}</small></td><td><div class="doan">{bar(r["Cosine với tên đúng"], MIN_MEMBER_COSINE)}</div></td>
        <td>{so(r["Cosine với tên đúng"])}</td><td>{so(r["Cách biệt với người thứ 2"])}</td><td><span class="ket {"xanh" if r["Khớp đúng người"] == "Có" else "do"}">{"Đúng người" if r["Khớp đúng người"] == "Có" else "Nhầm"}</span></td></tr>''' for r in df.to_dict("records"))
    return f'''<b>{ok}/{len(df)}</b><p>tên gõ sai vẫn ra đúng người.</p><p>Thấp nhất là "{escape(low["Tên gõ sai"])}" với cosine {so(low["Cosine với tên đúng"])}, vẫn trên ngưỡng nhận người quen {so(MIN_MEMBER_COSINE, 2)}.</p>''', \
        f"<tr><th>Tên gõ sai</th><th>Vạch đỏ là ngưỡng {so(MIN_MEMBER_COSINE, 2)}</th><th>Cosine</th><th>Hơn người thứ 2</th><th>Kết quả</th></tr>{rows}"


def case_junk():
    df = build_ni4_junk_df()
    blocked = (df["Kết quả"] == "Chặn").sum()
    rows = "".join(f'''<tr><td>{escape(r["Đầu vào"])}</td><td><span class="ket {"do" if r["Kết quả"] == "Chặn" else "xanh"}">{"Chặn" if r["Kết quả"] == "Chặn" else "Làm sạch rồi dùng"}</span></td>
        <td>{escape(r["Thông báo"] if r["Kết quả"] == "Chặn" else "Còn lại: " + r["Tên đưa vào mô hình"])}</td></tr>''' for r in df.to_dict("records"))
    return f"<b>{blocked}/{len(df)}</b><p>đầu vào rác bị chặn trước khi tới mô hình.</p><p>{len(df) - blocked} đầu vào còn lại có tên thật bên trong, app bỏ phần thừa rồi dùng tiếp.</p>", \
        f"<tr><th>Đầu vào</th><th>App làm gì</th><th>Vì sao</th></tr>{rows}"


def case_taubyte():
    df = build_taubyte_check_df()
    cos = df["Cosine (Local vs Taubyte)"]
    rows = "".join(f'<tr><td>{escape(r["Họ và tên"])}<small>{r["Nhóm"]}</small></td><td>{so(r["Cosine (Local vs Taubyte)"], 6)}</td><td>{so(r["Sai lệch lớn nhất"], 8)}</td></tr>' for r in df.to_dict("records"))
    return f"<b>{(cos >= .9999).sum()}/{len(df)}</b><p>vector tính trên máy này trùng với vector lấy từ Taubyte.</p><p>Cosine thấp nhất {so(cos.min(), 6)}.</p>", \
        f"<tr><th>Họ và tên</th><th>Cosine giữa hai vector</th><th>Số lệch nhiều nhất trong 384 số</th></tr>{rows}"


TINH_HUONG = {
    "Bỏ dấu, đảo tên": (case_ni1, list(dict.fromkeys(v for _, v, _ in NI1_CASES))),
    "Tên nước ngoài": (case_ni2, [q for _, q, _ in NI2_CASES]),
    "Hình có nói đúng không": (case_ni3, []),
    "Gõ sai": (case_typo, [t for _, t, _ in NI4_TYPO_CASES]),
    "Nhập rác": (case_junk, ["123456", "Hoàng123", "Trần Minh Hoàng 😀"]),
    "So với Taubyte": (case_taubyte, []),
}


def use_sample(key):
    """Bấm một tên mẫu: đưa vào ô nhập và xem ngay trên bản đồ."""
    picked, st.session_state[key] = st.session_state[key], None
    if picked:
        st.session_state.ten = picked
        st.session_state.chon = MOI
        st.session_state.cuon = key == "mau_tinh_huong"


def main():
    st.set_page_config(page_title="Vector embedding tên người", page_icon=":material/scatter_plot:", layout="wide")
    st.html(HERE / "app.css")
    state = st.session_state
    state.setdefault("ten", "Phạm Minh Đức")
    state.setdefault("chon", MOI)

    with st.container(key="dau"):
        st.html('<h1 class="ten">Tên người thành vector</h1><p class="nho">Mỗi tên thành 384 con số, tên càng giống nhau thì vector càng cùng hướng. Mô hình chạy ngay trên máy này</p>')

    left, right = st.columns([1, 2.7])
    with left:
        with st.container(key="nhap"):
            typed = st.text_input("Nhập một tên bất kỳ", key="ten", on_change=lambda: state.update(chon=MOI))
            st.pills("Thử nhanh", ["Tran Minh Hoang", "Dinh Thanh Tung", "T. M. Hoàng", "Phạm Minh Đức", "王伟"], key="mau", on_change=use_sample, args=("mau",))
            repo = st.segmented_control("Mô hình", [MODEL_REPO, MULTI_REPO], format_func={MODEL_REPO: "Tiếng Anh, L6", MULTI_REPO: "Đa ngữ, L12"}.get, default=MODEL_REPO, required=True, key="mo_hinh",
                                        help="all-MiniLM-L6-v2 là mô hình của Taubyte. paraphrase-multilingual-MiniLM-L12-v2 đọc được chữ Trung, Nhật, Nga, Ả Rập.")
            strip_accents = st.toggle("Bỏ dấu, đổi Đ thành D", key="bo_dau", help="Áp dụng cho cả tên nhập vào và 7 tên gốc.")
            sort_tokens = st.toggle("Sắp lại thứ tự từ", key="sap_tu", help="Để \"Hoàng Trần Minh\" khớp với \"Trần Minh Hoàng\".")
            problem, notes, name = "", [], ""
            try:
                name, notes = validate_name(typed)
            except ValueError as exc:
                problem = str(exc)
            for note in notes:
                st.html(f'<div class="ket xam">{escape(note)}</div>')

    use_norm = strip_accents or sort_tokens
    prepare = lambda text: normalize_name(text, strip_accents, sort_tokens) if use_norm else text
    records = load_reference_records()
    names, groups = [r["name"] for r in records], [r["group"] for r in records]
    raw = np.vstack([r["embedding"] for r in records])
    X, vec, raw_vec, unknown, ms = raw, None, None, 0, 0.0
    try:
        # Vector lưu sẵn là của all-MiniLM-L6-v2; đổi mô hình thì embed lại, không trộn hai không gian vector.
        if repo != MODEL_REPO:
            raw = np.vstack([embed_text(n, repo)[0] for n in names])
        X = np.vstack([embed_text(prepare(n), repo)[0] for n in names]) if use_norm else raw
        if name:
            raw_vec, _ = embed_text(name, repo)
            vec, ms = embed_text(prepare(name), repo)
            unknown = unknown_tokens(prepare(name), repo)
    except Exception as exc:  # chưa tải được mô hình: vẫn xem được 7 tên đã có vector
        problem = f"Chưa tải được mô hình nên chỉ xem được 7 tên có sẵn. Kiểm tra mạng rồi mở lại app. ({type(exc).__name__})"
        X, vec = np.vstack([r["embedding"] for r in records]), None

    C, var = project(X, vec)
    if vec is not None:
        X, names, groups = np.vstack([X, vec]), names + [name], groups + [NHOM_MOI]
    S = cosine_matrix(X)
    member = range(len(MEMBER_FILES))

    with left.container(key="ketqua", height="stretch"):
        if vec is None:
            st.html(f'<div class="trong"><b>Chưa so được tên này</b>{escape(problem)}</div>')
        else:
            sims = S[-1, :len(MEMBER_FILES)]
            before = [cosine_sim(raw_vec, raw[k]) for k in member] if use_norm else [None] * len(member)
            order = sorted(member, key=lambda k: -sims[k])
            best = order[0]
            if unknown:
                tone, text = "do", f"Mô hình không đọc được {unknown} chữ trong tên này, kết quả không đáng tin. Hãy đổi sang mô hình đa ngữ."
            elif repo != MODEL_REPO:
                tone, text = "xam", "Mô hình đa ngữ chưa có ngưỡng nhận người lạ, chỉ dùng để xếp hạng."
            elif sims[best] < MIN_MEMBER_COSINE:
                tone, text = "vang", f"Không đủ giống ai trong nhóm, dưới ngưỡng {so(MIN_MEMBER_COSINE, 2)}"
            else:
                tone, text = "xanh", f"Đủ giống, trên ngưỡng {so(MIN_MEMBER_COSINE, 2)}"
            rows = "".join(f'<div class="h {"nhat" if k == best else ""}"><span>{escape(names[k])}</span><span>{so(sims[k])}</span><div class="r">{bar(sims[k], before[k])}</div></div>' for k in order)
            extra = f'<p class="nho" style="margin-top:8px">So sánh dạng "{escape(prepare(name))}". Vạch đỏ là cosine trước khi chuẩn hóa.</p>' if use_norm else ""
            st.html(f'''<p class="kq">Trong nhóm, giống nhất với</p><p class="ai">{escape(names[best])}</p><p class="to">{so(sims[best])}</p>
                <span class="ket {tone}">{text}</span><div class="cos">{rows}</div>{extra}<p class="nho" style="margin-top:8px">Mô hình đổi tên thành vector trong {so(ms, 1)} mili giây</p>''')

    keys = ([MOI] if vec is not None else []) + [r["name"] for r in records]
    if state.chon not in keys:
        state.chon = keys[0]
    with right.container(key="khonggian", height="stretch"):
        chosen = st.pills("Đang xem hàng xóm của", keys, format_func=lambda n: short(name) + " (vừa nhập)" if n == MOI else short(n), key="chon", required=True)
        i = len(names) - 1 if chosen == MOI else names.index(chosen)
        true3 = nearest3(1 - S)
        shown = {d: map_neighbours(C[:, :d]) for d in (2, 3)}
        near = "".join(f"<span>{escape(names[j])} <b>{so(S[i, j])}</b></span>" for j in true3[i])
        st.html(f'<div class="kg"><h2>{escape(names[i])}</h2><div><div class="gan">{near}</div></div></div>')
        big, small = st.columns([1.3, 1])
        for d, col in ((3, big), (2, small)):
            hit = len(set(true3[i]) & set(shown[d][i]))
            total = sum(len(set(a) & set(b)) for a, b in zip(true3, shown[d]))
            with col.container(key=f"khoi{d}", height="stretch"):
                net = links(i, true3, shown[d])
                if d == 3:
                    st.plotly_chart(draw_3d(names, groups, C, i, net, S[i], var), width="stretch", key="pca3d", theme=None, config=dict(displayModeBar=False, scrollZoom=False))
                else:
                    st.plotly_chart(draw_2d(names, groups, C, i, net, S[i], var), width="stretch", key="pca2d", theme=None, config=dict(displayModeBar=False, scrollZoom=False))
                low = '<p class="canh">Hình giữ dưới 2/3 hàng xóm, hãy xem theo cosine</p>' if hit < 2 or total < 2 * len(names) else ""
                st.html(f'''<div class="giu"><b>{d}D</b><div><div class="r"><i style="width:{var[:d].sum():.1f}%"></i></div>Giữ <strong>{so(var[:d].sum(), 2)}%</strong> phương sai.
                    Đúng <strong>{hit}/3</strong> hàng xóm của {escape(short(names[i]))}, <strong>{total}/{3*len(names)}</strong> của mọi tên{low}</div></div>''')
        st.html(f'''<div class="chu-giai"><span><i style="background:{MAU[NHOM_TV]}"></i>Thành viên</span><span><i class="v" style="background:{MAU[NHOM_NN]}"></i>Tên ngẫu nhiên</span><span><i style="background:#fff"></i>Tên vừa nhập</span><span><i style="background:{VANG}"></i>Đang xem</span>
            <span><i class="n" style="border-color:{LEN}"></i>Gần thật, hình vẽ đúng</span><span><i class="n d" style="border-color:{VANG}"></i>Gần thật nhưng hình đẩy ra xa</span><span><i class="n d" style="border-color:{XUONG}"></i>Hình vẽ gần nhưng thật ra không</span></div>''')

    j = int(true3[i][0])
    left, right = st.columns([1.55, 1])
    with left.container(key="matran", height="stretch"):
        st.html(f'<h2 class="o-ten">Ma trận cosine</h2><p class="nho">Tính trên đủ 384 chiều, càng đậm càng giống. Ô viền vàng là người gần {escape(short(names[i]))} nhất</p>{matrix_html(names, S, i, j)}')
    with right.container(key="vector", height="stretch"):
        a, b = X[i] / np.linalg.norm(X[i]), X[j] / np.linalg.norm(X[j])
        limit = np.percentile(np.abs(np.concatenate([a, b])), 97)
        st.html(f'''<h2 class="o-ten">384 con số trông thế nào</h2><p class="nho">Mỗi ô là một chiều: xanh là số dương, cam là số âm, đậm là lớn</p>
            <div class="vec" style="margin-top:12px"><p>{escape(names[i])}<img alt="Vector của {escape(names[i], quote=True)}" src="{strip(a, limit, "#1F5FBF", "#C8641B")}"></p>
            <p>{escape(names[j])}<img alt="Vector của {escape(names[j], quote=True)}" src="{strip(b, limit, "#1F5FBF", "#C8641B")}"></p>
            <p>Nhân từng cặp ô: xanh lá là cùng dấu, đỏ là trái dấu<img alt="Tích từng cặp" src="{strip(a * b, np.percentile(np.abs(a * b), 97), "#08795A", "#C22F36")}"></p>
            <div class="tong"><b>{so(float((a * b).sum()))}</b>Cộng 384 tích lại ra đúng cosine giữa {escape(short(names[i]))} và {escape(short(names[j]))}: {so(float((a * b)[a * b > 0].sum()))} cùng dấu trừ {so(-float((a * b)[a * b < 0].sum()))} trái dấu.</div></div>''')

    with st.container(key="tinhhuong"):
        st.html('<h2 class="o-ten">Nếu người dùng nhập không như mong đợi?</h2>')
        case = st.segmented_control("Tình huống", list(TINH_HUONG), default="Bỏ dấu, đảo tên", required=True, key="tinh_huong", label_visibility="collapsed")
        build, samples = TINH_HUONG[case]
        try:
            with st.spinner("Đang tính bằng mô hình thật"):
                big, table = build()
            st.html(f'<div class="th"><div class="lon">{big}</div><div class="bang"><table>{table}</table></div></div>')
        except Exception as exc:
            st.html(f'<div class="trong"><b>Chưa tính được phần này</b>Cần tải mô hình ở lần chạy đầu. Kiểm tra mạng rồi mở lại app. ({type(exc).__name__})</div>')
        if samples:
            st.pills("Đưa một tên lên bản đồ", samples, key="mau_tinh_huong", on_change=use_sample, args=("mau_tinh_huong",))
    if state.pop("cuon", False):
        st.html(f"<script>/*{escape(typed[:30])}*/document.querySelector('[data-testid=stMain]').scrollTo({{top:0,behavior:'smooth'}})</script>", unsafe_allow_javascript=True)


if __name__ == "__main__":
    main()
