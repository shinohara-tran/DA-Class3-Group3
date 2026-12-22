"""Task C02 + NI-1 (Tasks mới): App Streamlit Phần I — Embedding tên, chuẩn hóa & PCA 2D/3D.

Tính năng:
- NI-2: Chọn mô hình all-MiniLM-L6-v2 hoặc paraphrase-multilingual-MiniLM-L12-v2, so 2 mô hình trên tên nước ngoài.
- C02: Nhập một tên bất kỳ -> embed local bằng Xenova/all-MiniLM-L6-v2 (onnx/model_quantized.onnx,
  khớp vector Taubyte >= 0.999 trên 4 thành viên), tính Cosine với 4 thành viên và chấm lên PCA 2D/3D.
- NI-1: Xử lý tên bỏ dấu (gồm cả Đ->D), đảo thứ tự họ tên, viết tắt (VD: "Tran Minh Hoang",
  "Hoàng Trần Minh", "T. M. Hoàng") với tùy chọn chuẩn hóa cả hai phía và bảng so sánh trước/sau.

Chạy ứng dụng:
    streamlit run part1/app.py
"""

import json
import re
import time
import unicodedata
from pathlib import Path

import numpy as np
import onnxruntime as ort
import pandas as pd
import plotly.express as px
import streamlit as st
from huggingface_hub import hf_hub_download
from sklearn.decomposition import PCA
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parent.parent
NAMES_DIR = ROOT / "data" / "names"
MEMBER_FILES = ["hoang.json", "binh.json", "huy.json", "tung.json"]
MODEL_REPO = "Xenova/all-MiniLM-L6-v2"
MULTI_REPO = "Xenova/paraphrase-multilingual-MiniLM-L12-v2"
ONNX_FILE = "onnx/model_quantized.onnx"

COLOR_MAP = {
    "Thành viên nhóm": "#1f77b4",
    "Tên ngẫu nhiên (seed=42)": "#e6550d",
    "Tên mới nhập": "#10b981",
}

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


def is_name_char(ch: str) -> bool:
    # Nguyên âm chữ Ấn Độ, Thái... là dấu kết hợp (Mn/Mc), isalpha() trả False; U+FE0F là đuôi của emoji.
    return ch.isalpha() or ch in " .-'・" or (unicodedata.category(ch) in ("Mn", "Mc") and ch != "\ufe0f")


def validate_name(text: str) -> tuple[str, list[str]]:
    """NI-4: kiểm tra tên trước khi embed. Trả (tên đã làm sạch, cảnh báo); lỗi chặn thì raise ValueError."""
    s = " ".join(text.split())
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
    cleaned = " ".join("".join(ch for ch in s if is_name_char(ch)).split())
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


@st.cache_resource(show_spinner="Đang tải mô hình (ONNX local)...")
def load_embedder(repo: str = MODEL_REPO):
    import os
    folder = os.getenv("MINILM_DIR") if repo == MODEL_REPO else None
    tok_path = str(Path(folder)/"tokenizer.json") if folder else hf_hub_download(repo, "tokenizer.json")
    model_path = str(Path(folder)/ONNX_FILE) if folder else hf_hub_download(repo, ONNX_FILE)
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
                "group": "Thành viên nhóm",
                "member": d.get("member", d["name"]),
                "embedding": np.array(d["embedding"], dtype=np.float64),
            }
        )
    random3 = json.loads((NAMES_DIR / "random3.json").read_text(encoding="utf-8"))
    for d in random3:
        records.append(
            {
                "name": d["name"],
                "group": "Tên ngẫu nhiên (seed=42)",
                "member": None,
                "embedding": np.array(d["embedding"], dtype=np.float64),
            }
        )
    return records


def cosine_sim(u: np.ndarray, v: np.ndarray) -> float:
    denom = float(np.linalg.norm(u) * np.linalg.norm(v))
    return float(np.dot(u, v) / denom) if denom > 0 else 0.0


def fidelity(original, projected):
    # Original space uses cosine, displayed coordinates use Euclidean distance.
    unit = original / np.linalg.norm(original, axis=1, keepdims=True).clip(min=1e-12)
    def nearest(dist):
        np.fill_diagonal(dist, np.inf)
        return np.argsort(dist, axis=1, kind="stable")[:, :3]
    reference = nearest(1 - unit @ unit.T)
    mapped = nearest(np.linalg.norm(projected[:, None] - projected[None, :], axis=2))
    return np.array([len(set(a) & set(b)) for a,b in zip(reference,mapped)])


def build_pca_plots(records: list[dict], new_name: str | None, new_vec: np.ndarray | None):
    X_ref = np.vstack([r["embedding"] for r in records])
    pca = PCA(n_components=3, random_state=42)
    coords_ref = pca.fit_transform(X_ref)
    var_ratio = pca.explained_variance_ratio_ * 100.0

    rows = [
        {
            "name": r["name"],
            "group": r["group"],
            "PC1": float(coords_ref[i, 0]),
            "PC2": float(coords_ref[i, 1]),
            "PC3": float(coords_ref[i, 2]),
        }
        for i, r in enumerate(records)
    ]

    if new_name and new_vec is not None:
        c_new = pca.transform(new_vec.reshape(1, -1))[0]
        rows.append(
            {
                "name": f"{new_name} (mới)",
                "group": "Tên mới nhập",
                "PC1": float(c_new[0]),
                "PC2": float(c_new[1]),
                "PC3": float(c_new[2]),
            }
        )

    df = pd.DataFrame(rows)

    fig_2d = px.scatter(
        df,
        x="PC1",
        y="PC2",
        color="group",
        symbol="group",
        text="name",
        color_discrete_map=COLOR_MAP,
        title=f"PCA 2D ({var_ratio[:2].sum():.2f}%)",
        labels={
            "PC1": f"PC1 ({var_ratio[0]:.2f}%)",
            "PC2": f"PC2 ({var_ratio[1]:.2f}%)",
            "group": "Nhóm",
        },
        height=520,
    )
    fig_2d.update_traces(
        marker=dict(size=13, line=dict(width=1.2, color="white")),
        textposition="top center",
        textfont=dict(size=12),
    )
    fig_2d.update_yaxes(scaleanchor="x", scaleratio=1, constrain="domain")
    fig_2d.update_xaxes(constrain="domain")
    fig_2d.update_layout(
        template="plotly_white",
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="left", x=0),
        margin=dict(l=40, r=40, t=70, b=40),
    )

    fig_3d = px.scatter_3d(
        df,
        x="PC1",
        y="PC2",
        z="PC3",
        color="group",
        symbol="group",
        text="name",
        color_discrete_map=COLOR_MAP,
        title=f"PCA 3D ({var_ratio[:3].sum():.2f}%)",
        labels={
            "PC1": f"PC1 ({var_ratio[0]:.2f}%)",
            "PC2": f"PC2 ({var_ratio[1]:.2f}%)",
            "PC3": f"PC3 ({var_ratio[2]:.2f}%)",
            "group": "Nhóm",
        },
        height=560,
    )
    fig_3d.update_traces(
        marker=dict(size=7, line=dict(width=0.8, color="white")),
        textposition="top center",
        textfont=dict(size=11),
    )
    fig_3d.update_layout(
        template="plotly_white",
        legend=dict(orientation="h", yanchor="top", y=-0.18, xanchor="left", x=0),
        scene=dict(camera=dict(eye=dict(x=1.8, y=-1.35, z=0.95))),
        margin=dict(l=10, r=10, t=70, b=10),
    )
    original = np.vstack([X_ref, new_vec]) if new_name and new_vec is not None else X_ref
    mapped = np.vstack([coords_ref, c_new]) if len(original)>len(X_ref) else coords_ref
    overlap = {dim: fidelity(original, mapped[:, :dim]) for dim in (2,3)}
    return fig_2d, fig_3d, var_ratio, overlap


def build_taubyte_check_df(records: list[dict]) -> pd.DataFrame:
    rows = []
    for r in records:
        v_loc, _ = embed_text(r["name"])
        cos = cosine_sim(r["embedding"], v_loc)
        max_diff = float(np.max(np.abs(r["embedding"] - v_loc)))
        rows.append(
            {
                "Họ và tên": r["name"],
                "Nhóm": r["group"],
                "Cosine (Local vs Taubyte)": round(cos, 6),
                "Sai lệch lớn nhất (L∞)": f"{max_diff:.2e}",
            }
        )
    return pd.DataFrame(rows)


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


@st.cache_data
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


def build_ni4_typo_df(members: list[dict]) -> pd.DataFrame:
    rows = []
    for case_type, typo, correct in NI4_TYPO_CASES:
        v, _ = embed_text(typo)
        sims = sorted(((cosine_sim(v, m["embedding"]), m["name"]) for m in members), reverse=True)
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


def main():
    st.set_page_config(
        page_title="Phần I — Vector Embedding Tên",
        page_icon="🧭",
        layout="wide",
    )
    st.title("Phần I: Vector Embedding & Trực quan hóa PCA 2D/3D")
    st.caption(
        f"Mô hình chạy local (`{ONNX_FILE}`, 384 chiều), chọn ở thanh bên — hỗ trợ chuẩn hóa bỏ dấu & đảo thứ tự (NI-1)."
    )

    records = load_reference_records()
    members = [r for r in records if r["group"] == "Thành viên nhóm"]

    with st.sidebar:
        st.header("Cấu hình")
        repo = st.radio(
            "Mô hình embedding (NI-2)",
            [MODEL_REPO, MULTI_REPO],
            format_func=lambda x: x.split("/")[1],
            help="Mô hình đa ngữ đọc được chữ Trung, Nhật, Nga, Ả Rập... Các tab NI-1, NI-4, C02 luôn dùng all-MiniLM-L6-v2.",
        )
        use_strip_accents = st.toggle(
            "Chuẩn hóa bỏ dấu + Đ→D cả 2 phía (NI-1)",
            value=False,
            help="Đưa cả tên nhập vào và tên 4 thành viên về chữ thường, không dấu (kể cả Đ→D) và bỏ dấu chấm viết tắt trước khi embed.",
        )
        use_sort_tokens = st.toggle(
            "Chuẩn hóa thứ tự từ (chống đảo họ tên)",
            value=False,
            help="Sắp xếp các từ theo bảng chữ cái trước khi embed để 'Hoàng Trần Minh' khớp 'Trần Minh Hoàng'.",
        )
        st.divider()
        sample_choice = st.selectbox(
            "Chọn nhanh tên mẫu / biến thể NI-1:",
            [
                "(Tự nhập)",
                "Phạm Minh Đức",
                "Tran Minh Hoang",
                "Dinh Thanh Tung",
                "Hoàng Trần Minh",
                "T. M. Hoàng",
                "John Smith",
                "Tanaka Hiroshi",
                "王伟",
            ],
        )

    default_text = "" if sample_choice == "(Tự nhập)" else sample_choice
    user_name = st.text_input(
        "Nhập họ và tên cần kiểm tra:",
        value=default_text or "Tran Minh Hoang",
        placeholder="VD: Tran Minh Hoang, Hoàng Trần Minh, T. M. Hoàng...",
    )
    try:
        user_name, ni4_notes = validate_name(user_name)
    except ValueError as exc:
        st.error(f"Không embed: {exc}")
        user_name, ni4_notes = "", []
    for note in ni4_notes:
        st.warning(note)

    tab_main, tab_ni1, tab_ni2, tab_ni4, tab_verify = st.tabs(
        [
            "🔍 Thử nghiệm tên mới & PCA 2D/3D",
            "🧪 NI-1: Bỏ dấu, đảo tên, viết tắt",
            "🧪 NI-2: Tên nước ngoài, 2 mô hình",
            "🧪 NI-4: Nhập rác, gõ sai",
            "✅ Đối chiếu Local vs Taubyte (C02)",
        ]
    )

    with tab_main:
        if user_name:
            # Vector lưu sẵn là của all-MiniLM-L6-v2; đổi mô hình thì phải embed lại, không trộn hai không gian vector.
            if repo != MODEL_REPO:
                records = [{**r, "embedding": embed_text(r["name"], repo)[0]} for r in records]
            active_members = [r for r in records if r["group"] == "Thành viên nhóm"]
            use_norm = use_strip_accents or use_sort_tokens
            norm_input = normalize_name(
                user_name,
                strip_accents=use_strip_accents,
                sort_tokens=use_sort_tokens,
            )
            raw_vec, raw_ms = embed_text(user_name, repo)
            active_vec, active_ms = (embed_text(norm_input, repo) if use_norm else (raw_vec, raw_ms))

            if use_norm:
                st.info(
                    f"Đang bật chuẩn hóa cả 2 phía: `{user_name}` → `{norm_input}`"
                )

            sim_rows = []
            for r in active_members:
                cos_before = cosine_sim(raw_vec, r["embedding"])
                if use_norm:
                    m_norm = normalize_name(
                        r["name"],
                        strip_accents=use_strip_accents,
                        sort_tokens=use_sort_tokens,
                    )
                    m_vec, _ = embed_text(m_norm, repo)
                    cos_after = cosine_sim(active_vec, m_vec)
                    sim_rows.append(
                        {
                            "Thành viên": r["name"],
                            "Tên sau chuẩn hóa": m_norm,
                            "Cosine trước chuẩn hóa": round(cos_before, 4),
                            "Cosine sau chuẩn hóa": round(cos_after, 4),
                            "Δ thay đổi": round(cos_after - cos_before, 4),
                        }
                    )
                else:
                    sim_rows.append(
                        {
                            "Thành viên": r["name"],
                            "Cosine Similarity": round(cos_before, 4),
                        }
                    )

            sort_col = "Cosine sau chuẩn hóa" if use_norm else "Cosine Similarity"
            sim_rows.sort(key=lambda x: x[sort_col], reverse=True)
            best = sim_rows[0]

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Tên đang kiểm tra", user_name)
            c2.metric("Thành viên gần nhất", best["Thành viên"])
            c3.metric("Cosine cao nhất", f"{best[sort_col]:.4f}")
            c4.metric("Thời gian embed local", f"{active_ms:.1f} ms")
            n_unk = unknown_tokens(norm_input if use_norm else user_name, repo)
            if n_unk:
                st.warning(
                    f"Mô hình không biết {n_unk} ký tự/từ trong tên này (thành [UNK]), kết quả không đáng tin. "
                    "Hãy chọn mô hình đa ngữ ở thanh bên."
                )
            if repo != MODEL_REPO:
                st.info(
                    "Mô hình đa ngữ chưa có ngưỡng nhận người lạ: Đặng Quốc Khánh (người lạ) đạt 0,89, "
                    "cao hơn cả một số tên thành viên gõ sai (0,75). Chỉ dùng để xếp hạng."
                )
            elif best[sort_col] < MIN_MEMBER_COSINE:
                st.warning(
                    f"Không đủ giống ai trong nhóm: cosine cao nhất {best[sort_col]:.4f} < {MIN_MEMBER_COSINE}. "
                    "Có thể là người lạ, tên viết tắt hoặc không phải tên người."
                )

            st.subheader("Độ tương đồng Cosine với 4 thành viên nhóm")
            st.dataframe(pd.DataFrame(sim_rows), use_container_width=True, hide_index=True)

            pca_records = records
            if use_norm:
                pca_records = [
                    {
                        **r,
                        "embedding": embed_text(
                            normalize_name(
                                r["name"],
                                strip_accents=use_strip_accents,
                                sort_tokens=use_sort_tokens,
                            ),
                            repo,
                        )[0],
                    }
                    for r in records
                ]

            fig_2d, fig_3d, var_ratio, overlap = build_pca_plots(pca_records, user_name, active_vec)
            st.subheader("Hình chiếu giữ được bao nhiêu thông tin?")
            for dim, col in zip((2,3), st.columns(2)):
                counts = overlap[dim]
                col.metric(f"PCA {dim}D · Phương sai giữ lại", f"{var_ratio[:dim].sum():.2f}%")
                col.write(f"Trùng top 3 trung bình: {counts.mean()/3:.1%} · Tên vừa nhập: {counts[-1]}/3")
                if counts[-1] < 2 or counts.mean() < 2:
                    col.warning("Độ trùng thấp (dưới 2/3). Hãy đối chiếu thứ hạng cosine trước khi kết luận.")
            st.caption("So sánh 3 tên gần nhất theo cosine 384 chiều và khoảng cách Euclid trên hình, bỏ chính điểm đang xét. PCA khớp trên 7 tên gốc, độ trùng tính cả tên vừa nhập.")
            with st.expander("Số hàng xóm trùng theo từng tên"):
                st.dataframe(pd.DataFrame({"Tên":[r["name"] for r in pca_records]+[user_name],
                                           "2D (trên 3)":overlap[2],"3D (trên 3)":overlap[3]}))
            col_l, col_r = st.columns(2)
            with col_l:
                st.plotly_chart(fig_2d, use_container_width=True)
            with col_r:
                st.plotly_chart(fig_3d, use_container_width=True)
            st.caption(
                f"Phương sai PCA giải thích (fit trên 7 tên gốc): "
                f"PC1 = {var_ratio[0]:.2f}%, PC2 = {var_ratio[1]:.2f}% (2D = {var_ratio[:2].sum():.2f}%), "
                f"PC3 = {var_ratio[2]:.2f}% (3D = {var_ratio[:3].sum():.2f}%)."
            )
        else:
            st.info("Nhập một họ tên hợp lệ để tạo vector embedding.")

    with tab_ni1:
        st.subheader("Bảng so sánh Cosine trước và sau chuẩn hóa (Tình huống NI-1)")
        st.caption(
            "Kiểm thử 3 nhóm biến thể thường gặp khi nhập liệu tài chính/KYC: bỏ dấu (gồm chữ Đ), đảo thứ tự họ tên và viết tắt."
        )
        ni1_df = build_ni1_benchmark_df()
        st.dataframe(ni1_df, use_container_width=True, hide_index=True)
        st.markdown(
            "**Nhận xét ngắn:**\n"
            "1. Với tên **bỏ dấu không chứa chữ Đ** (`Tran Minh Hoang`, `Nguyen Tien Binh`), `all-MiniLM-L6-v2` đã tự bỏ dấu thanh trong tokenizer nên cosine trước và sau chuẩn hóa đều đạt `1,0000`.\n"
            "2. Với tên **chứa chữ Đ** (`Dinh Thanh Tung`, `Nguyen Duc Huy Hoang`), tokenizer không tự chuyển `Đ → D` khiến cosine ban đầu tụt xuống `0,82–0,89`; sau khi chuẩn hóa `Đ → D` cả hai phía, cosine phục hồi lên **`1,0000`** (`+0,11` đến `+0,18`).\n"
            "3. Với tên **đảo thứ tự họ tên** (`Hoàng Trần Minh`, `Bình Nguyễn Tiến`), cosine gốc đạt `0,96–0,97`; khi bật thêm sắp xếp từ (`sort_tokens`), hai chuỗi trở nên đồng nhất và đạt **`1,0000`**.\n"
            "4. Với tên **viết tắt** (`T. M. Hoàng`, `N. T. Bình`), việc bỏ dấu chấm giúp tăng nhẹ cosine (`0,621 → 0,656` và `0,523 → 0,532`), nhưng điểm vẫn chỉ ở mức trung bình (`0,50–0,68`) do mất thông tin âm tiết họ/đệm — trong thực tế KYC cần kết hợp so khớp quy tắc chữ cái đầu thay vì chỉ dùng cosine embedding."
        )

    with tab_ni2:
        st.subheader("Mô hình nào tìm đúng tên nước ngoài hơn")
        ni2_df = build_ni2_df()
        st.caption(
            "Mỗi tên nhập có 1 tên đúng (cùng tên, cách viết khác) nằm trong danh sách gồm tên đúng, "
            "tên gây nhiễu và 7 tên của nhóm. Hạng 1 = mô hình chọn đúng."
        )
        cols = st.columns(4)
        for i, kind in enumerate(["Khác hệ chữ", "Chữ Latin"]):
            part = ni2_df[ni2_df["Loại"] == kind]
            for j, label in enumerate(["L6", "đa ngữ"]):
                cols[2 * i + j].metric(f"{kind} — {label}", f"{(part[f'Hạng tên đúng ({label})'] == 1).sum()}/{len(part)}")
        st.dataframe(ni2_df, use_container_width=True, hide_index=True)

    with tab_ni4:
        st.subheader("Đầu vào không hợp lệ: app chặn hay làm sạch")
        st.dataframe(build_ni4_junk_df(), use_container_width=True, hide_index=True)
        st.subheader("Gõ sai 1 chữ: mô hình còn nhận ra đúng người không")
        st.caption("Cách biệt = cosine với người gần nhất trừ người thứ 2; càng nhỏ càng dễ nhận nhầm.")
        st.dataframe(build_ni4_typo_df(members), use_container_width=True, hide_index=True)

    with tab_verify:
        st.subheader("Đối chiếu vector chạy local (ONNX) với vector lấy từ Taubyte")
        check_df = build_taubyte_check_df(records)
        member_cos = check_df[check_df["Nhóm"] == "Thành viên nhóm"]["Cosine (Local vs Taubyte)"]
        m1, m2, m3 = st.columns(3)
        m1.metric("Cosine TB (4 thành viên)", f"{member_cos.mean():.6f}")
        m2.metric("Cosine thấp nhất (4 TV)", f"{member_cos.min():.6f}")
        m3.metric(
            "Số tên khớp 1,0000 (7 tên)",
            f"{(check_df['Cosine (Local vs Taubyte)'] >= 0.9999).sum()} / 7",
        )
        st.dataframe(check_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
