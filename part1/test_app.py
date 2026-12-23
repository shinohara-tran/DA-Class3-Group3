"""NI-2, NI-4: kiểm tra xác thực tên và lựa chọn mô hình. Chạy: pytest -q part1/test_app.py"""
import sys
from pathlib import Path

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
    members = [r for r in records if r["group"] == "Thành viên nhóm"]
    strangers = [r for r in records if r["group"] != "Thành viên nhóm"]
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
    at.text_input[0].set_value("王伟")
    if multilingual:
        at.radio[0].set_value(app.MULTI_REPO)
    at.toggle[0].set_value(True).run()
    assert not at.exception
    assert any("[UNK]" in w.value for w in at.warning) != multilingual


def test_local_khop_taubyte():
    """C02: cả 7 tên phải khớp vector lấy từ taubyte (cosine >= 0,999)."""
    for r in app.load_reference_records():
        assert app.cosine_sim(r["embedding"], app.embed_text(r["name"])[0]) >= 0.999, r["name"]
