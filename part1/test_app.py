"""NI-2, NI-4: kiểm tra xác thực tên và lựa chọn mô hình. Chạy: pytest -q part1/test_app.py"""
import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import app  # noqa: E402


@pytest.mark.parametrize("raw", ["", "   ", "123456", "😀😀😀", "!!! ???", "Trần " * 40])
def test_blocked(raw):
    with pytest.raises(ValueError):
        app.validate_name(raw)


def test_clean_names_pass_unchanged():
    for name in ["Trần Minh Hoàng", "T. M. Hoàng", "Nguyễn-Văn A", "王伟", "O'Neil"]:
        assert app.validate_name(name) == (name, [])


def test_emoji_and_digits_removed_with_notes():
    assert app.validate_name("Trần Minh Hoàng 😀")[0] == "Trần Minh Hoàng"
    cleaned, notes = app.validate_name("  Hoàng123 ")
    assert cleaned == "Hoàng" and len(notes) == 1


def test_junk_table_covers_every_case():
    df = app.build_ni4_junk_df()
    assert len(df) == len(app.NI4_JUNK_CASES)
    assert set(df["Kết quả"]) == {"Chặn", "Cho embed"}


def test_strangers_fall_below_member_threshold():
    records = app.load_reference_records()
    members = [r for r in records if r["group"] == app.NHOM_TV]
    strangers = [r for r in records if r["group"] != app.NHOM_TV]
    assert len(members) == 4 and len(strangers) == 3
    for s in strangers:
        assert max(app.cosine_sim(s["embedding"], m["embedding"]) for m in members) < app.MIN_MEMBER_COSINE


def test_non_latin_names_kept_intact():
    for name in ["राहुल शर्मा", "สมชาย ใจดี", "ジョン・スミス", "محمد علي", "김민준"]:
        assert app.validate_name(name) == (name, [])
    assert app.validate_name("❤️ An")[0] == "An"


def test_ni2_multilingual_better_across_scripts():
    """Cần tải 2 mô hình ở lần chạy đầu."""
    df = app.build_ni2_df()
    cross = df[df["Loại"] == "Khác hệ chữ"]
    assert (cross["Hạng tên đúng (đa ngữ)"] == 1).sum() > (cross["Hạng tên đúng (L6)"] == 1).sum()
    assert app.unknown_tokens("王伟", app.MODEL_REPO) == 1
    assert app.unknown_tokens("王伟", app.MULTI_REPO) == 0


@pytest.mark.parametrize("multilingual", [False, True])
def test_app_runs_with_each_model(multilingual):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(app.__file__, default_timeout=120).run()
    at.text_input(key="ten").set_value("王伟")
    if multilingual:
        at.button_group(key="mo_hinh").set_value(app.MULTI_REPO)
    at.toggle(key="bo_dau").set_value(True).run()
    assert not at.exception
    page = " ".join(e.proto.body for e in at.get("html"))
    assert ("không đọc được" in page) != multilingual


def test_local_khop_taubyte():
    """C02: cả 7 tên phải khớp vector lấy từ taubyte (cosine >= 0,999)."""
    for r in app.load_reference_records():
        assert app.cosine_sim(r["embedding"], app.embed_text(r["name"])[0]) >= 0.999, r["name"]


def _reference():
    recs = app.load_reference_records()
    return [r["name"] for r in recs], np.vstack([r["embedding"] for r in recs])


def test_map_numbers_match_report():
    """Số trên trang phải trùng bảng trong báo cáo."""
    names, X = _reference()
    table = pd.read_csv(Path(__file__).parents[1] / "report" / "bang_1_1_cosine_matrix.csv", index_col=0)
    assert list(table.index) == names
    assert np.allclose(app.cosine_matrix(X), table.to_numpy(float), atol=6e-5)
    _, var = app.project(X)
    assert [round(float(v), 2) for v in var] == [26.60, 21.65, 17.03]


def test_labels_stay_in_frame_and_apart():
    names, X = _reference()
    P = app.project(X)[0][:, :2] * 200
    texts = [app.short(n) for n in names]
    off = app.label_offsets(P, texts, 310)
    at = P + np.array([(dx, -dy) for dx, dy in off])
    mid = (P[:, 0].min() + P[:, 0].max()) / 2
    for i, a in enumerate(at):
        assert abs(a[0] - mid) + 4.6 * len(texts[i]) <= 155
        for j in range(i):
            assert abs(a[1] - at[j][1]) >= 22 or abs(a[0] - at[j][0]) >= 4.6 * (len(texts[i]) + len(texts[j]))


@pytest.mark.parametrize("raw,clean", [
    (unicodedata.normalize("NFD", "Trần Minh Hoàng"), "Trần Minh Hoàng"),
    ("Conan O’Brien", "Conan O'Brien"),
    ("Nguyễn,Văn A", "Nguyễn Văn A"),
    ("Đỗ Nhung (Lan)", "Đỗ Nhung Lan"),
    ("Nguyễn\u200bVăn A", "Nguyễn Văn A"),
])
def test_same_name_typed_differently(raw, clean):
    assert app.validate_name(raw)[0] == clean


def test_cached_model_needs_no_network(monkeypatch):
    """Đã tải rồi thì không hỏi mạng nữa; chưa có mới tải."""
    calls = []

    def download(repo, file, local_files_only=False):
        calls.append(local_files_only)
        if local_files_only and file == "chua_co":
            raise app.LocalEntryNotFoundError("chưa có")
        return file
    monkeypatch.setattr(app, "hf_hub_download", download)
    assert app.fetch("m", "da_co") == "da_co" and calls == [True]
    assert app.fetch("m", "chua_co") == "chua_co" and calls == [True, True, False]
