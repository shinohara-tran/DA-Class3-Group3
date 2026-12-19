"""Task C02 (Tasks mới): App Streamlit Phần I — Embedding tên & trực quan hóa PCA 2D/3D.

Tính năng:
- Nhập một tên bất kỳ -> embed local bằng Xenova/all-MiniLM-L6-v2 (onnx/model_quantized.onnx,
  khớp với vector Taubyte: cosine trung bình 0.9990 trên 4 thành viên, 1.0000 trên 3/4 thành viên).
- Tính Cosine Similarity giữa tên mới với 4 thành viên nhóm (và 3 tên ngẫu nhiên).
- Chiếu và chấm điểm tên mới lên biểu đồ PCA 2D (tỷ lệ 1:1) và PCA 3D (Plotly) cùng 7 tên cũ.
- Bảng đối chiếu trực tiếp vector chạy local với vector lấy từ Taubyte (nghiệm thu C02).

Chạy ứng dụng:
    streamlit run part1/app.py
"""

import json
import time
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
ONNX_FILE = "onnx/model_quantized.onnx"

COLOR_MAP = {
    "Thành viên nhóm": "#1f77b4",
    "Tên ngẫu nhiên (seed=42)": "#e6550d",
    "Tên mới nhập": "#10b981",
}


@st.cache_resource(show_spinner="Đang tải mô hình all-MiniLM-L6-v2 (ONNX local)...")
def load_embedder():
    tok_path = hf_hub_download(MODEL_REPO, "tokenizer.json")
    model_path = hf_hub_download(MODEL_REPO, ONNX_FILE)
    tok = Tokenizer.from_file(tok_path)
    tok.no_padding()
    sess = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    return tok, sess


def embed_text(text: str) -> tuple[np.ndarray, float]:
    tok, sess = load_embedder()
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
        title=f"Không gian PCA 2D (tổng phương sai: {var_ratio[:2].sum():.2f}%)",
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
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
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
        title=f"Không gian PCA 3D (tổng phương sai: {var_ratio[:3].sum():.2f}%)",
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
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        scene=dict(camera=dict(eye=dict(x=1.8, y=-1.35, z=0.95))),
        margin=dict(l=10, r=10, t=70, b=10),
    )
    return fig_2d, fig_3d, var_ratio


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


def main():
    st.set_page_config(
        page_title="Phần I — Vector Embedding Tên",
        page_icon="🧭",
        layout="wide",
    )
    st.title("Phần I: Vector Embedding & Trực quan hóa PCA 2D/3D")
    st.caption(
        f"Mô hình chạy local: `{MODEL_REPO}` (`{ONNX_FILE}`, 384 chiều) — khớp chuẩn trình duyệt Taubyte."
    )

    records = load_reference_records()
    members = [r for r in records if r["group"] == "Thành viên nhóm"]

    with st.sidebar:
        st.header("Cấu hình")
        st.info(
            "Nhập một tên bất kỳ để tạo vector 384 chiều ngay trên máy, "
            "tính Cosine Similarity với 4 thành viên nhóm và chiếu lên không gian PCA 2D/3D."
        )
        sample_choice = st.selectbox(
            "Hoặc chọn nhanh tên mẫu:",
            ["(Tự nhập)", "Phạm Minh Đức", "Nguyễn Văn An", "Trần Thị Hương", "Nguyễn Tiến Bình"],
        )

    default_text = "" if sample_choice == "(Tự nhập)" else sample_choice
    user_name = st.text_input(
        "Nhập họ và tên cần kiểm tra:",
        value=default_text or "Phạm Minh Đức",
        placeholder="VD: Phạm Minh Đức",
    ).strip()

    tab_main, tab_verify = st.tabs(
        ["🔍 Thử nghiệm tên mới & PCA 2D/3D", "✅ Đối chiếu Local vs Taubyte (C02)"]
    )

    with tab_main:
        if user_name:
            new_vec, elapsed_ms = embed_text(user_name)

            sim_members = [
                {
                    "Thành viên": r["name"],
                    "Cosine Similarity": round(cosine_sim(new_vec, r["embedding"]), 4),
                }
                for r in members
            ]
            sim_members.sort(key=lambda x: x["Cosine Similarity"], reverse=True)
            best = sim_members[0]

            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Tên đang kiểm tra", user_name)
            c2.metric("Thành viên gần nhất", best["Thành viên"])
            c3.metric("Cosine cao nhất", f"{best['Cosine Similarity']:.4f}")
            c4.metric("Thời gian embed local", f"{elapsed_ms:.1f} ms")

            st.subheader("Độ tương đồng Cosine với 4 thành viên nhóm")
            st.dataframe(pd.DataFrame(sim_members), use_container_width=True, hide_index=True)

            fig_2d, fig_3d, var_ratio = build_pca_plots(records, user_name, new_vec)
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
            st.warning("Vui lòng nhập một tên để tạo vector embedding.")

    with tab_verify:
        st.subheader("Đối chiếu vector chạy local (ONNX) với vector lấy từ Taubyte")
        check_df = build_taubyte_check_df(records)
        member_cos = check_df[check_df["Nhóm"] == "Thành viên nhóm"]["Cosine (Local vs Taubyte)"]
        m1, m2, m3 = st.columns(3)
        m1.metric("Cosine TB (4 thành viên)", f"{member_cos.mean():.6f}")
        m2.metric("Cosine thấp nhất (4 TV)", f"{member_cos.min():.6f}")
        m3.metric("Số tên khớp 1,0000 (7 tên)", f"{(check_df['Cosine (Local vs Taubyte)'] >= 0.9999).sum()} / 7")
        st.dataframe(check_df, use_container_width=True, hide_index=True)


if __name__ == "__main__":
    main()
