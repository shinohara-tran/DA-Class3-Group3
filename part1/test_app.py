"""NI-4: kiểm tra phần xác thực tên (không cần tải mô hình). Chạy: pytest -q part1/test_app.py"""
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
