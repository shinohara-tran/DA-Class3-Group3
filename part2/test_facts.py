"""Trả lời câu hỏi con số từ bảng số liệu: đúng số, đúng năm, và biết lúc nào không được trả lời. pytest -q part2/test_facts.py"""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import facts  # noqa: E402
import rag  # noqa: E402


@pytest.fixture(autouse=True)
def no_service(monkeypatch):
    def fail(*args, **kwargs):
        raise RuntimeError("không được gọi dịch vụ")
    monkeypatch.setattr(rag, "request_json", fail)


def rows(question):
    return [(r["ticker"], r["metric"], r["year"], r["value"]) for r in rag.ask(question).rows]


@pytest.mark.parametrize("question, expected", [
    ("Doanh thu của Apple năm tài chính 2023 là bao nhiêu?", [("AAPL", "revenue", 2023, 383285)]),
    ("doanh thu cua apple nam 2023", [("AAPL", "revenue", 2023, 383285)]),
    ("Doanh thu Mircosoft 2024", [("MSFT", "revenue", 2024, 245122)]),
    ("What was Microsoft's total revenue in FY'24?", [("MSFT", "revenue", 2024, 245122)]),
    ("Doanh thu và lợi nhuận ròng của NVIDIA năm 2025", [("NVDA", "revenue", 2025, 130497), ("NVDA", "net_income", 2025, 72880)]),
    ("Lợi nhuận ròng Tesla từ 2022 đến 2024", [("TSLA", "net_income", 2022, 12587), ("TSLA", "net_income", 2023, 14974), ("TSLA", "net_income", 2024, 7153)]),
    ("Doanh thu Intel 2 năm gần nhất", [("INTC", "revenue", 2023, 54228), ("INTC", "revenue", 2024, 53101)]),
    ("So sánh doanh thu Apple và Amazon năm 2024", [("AMZN", "revenue", 2024, 637959), ("AAPL", "revenue", 2024, 391035)]),
    ("Doanh thu TSMC năm 2024", [("TSM", "revenue", 2024, 2894308)]),
    ("VinFast lỗ ròng bao nhiêu năm 2024?", [("VFS", "net_income", 2024, -77354949)]),
])
def test_numbers(question, expected):
    assert rows(question) == expected


@pytest.mark.parametrize("question", [
    "Doanh thu iPhone của Apple năm 2023", "Doanh thu Apple ở Mỹ năm 2023", "Apple's US revenue in 2023", "Doanh thu Apple quý 3 năm 2025", "revenue of Google Cloud 2024",
    "Vì sao lợi nhuận Tesla giảm năm 2024?", "Lợi nhuận trước thuế của Apple 2023", "Doanh thu dự kiến của Tesla năm 2027", "current liabilities of Apple 2023",
    "What were Apple's total net sales in fiscal 2023, and which product category contributed the most?"])
def test_anything_not_fully_understood_goes_to_rag(question):
    """Còn một chữ không hiểu thì không được trả lời bằng số của cả công ty."""
    assert rag.quick_answer(question) is None


def test_checks_a_figure_and_growth():
    assert rag.ask("Doanh thu Apple 2023 có phải 383,3 tỷ USD không?").answer == "Đúng, báo cáo ghi 383,285 tỷ USD"
    assert rag.ask("Was Tesla total revenue $96.8 billion in 2022?").answer == "No, the report says $81,462 million"
    assert rag.ask("Doanh thu VinFast 2024 có phải 44 nghìn tỷ đồng không?").answer.startswith("Đúng")
    assert rag.ask("Doanh thu TSMC 2024 có phải 90 tỷ USD không?").answer.startswith("Không so được")
    # NVIDIA chia tách cổ phiếu 10 lấy 1 năm 2024: phải so với EPS đã trình bày lại (1,19), không phải 11,93.
    assert rag.ask("EPS của NVIDIA năm 2025 tăng bao nhiêu?").answer == "2,94 USD/cổ phiếu, tăng 147,1% so với năm 2024"


def test_missing_company_year_and_metric_are_said_out_loud():
    r = rag.ask("Doanh thu Samsung năm 2023 là bao nhiêu?")
    assert r.status == "no_company" and "Samsung" in r.answer and "13 công ty" in r.answer
    r = rag.ask("Doanh thu Apple năm 2015")
    assert r.status == "year_not_found" and "2021 đến 2025" in r.year_note
    assert rag.ask("Lợi nhuận gộp của Amazon năm 2023").status == "not_reported"


def test_every_number_is_in_its_source():
    """Mỗi con số phải đọc được trong đúng dòng và đúng đoạn báo cáo đã ghi."""
    store = facts.store()
    for f in store["facts"]:
        text = f"{abs(f['value']):,.10g}"
        text = text if f["metric"] != "eps" else f"{abs(f['value']):.2f}"
        assert text in f["line"].replace("$", "") and f["line"] in store["sources"][f["source"]]["text"], f


def test_balance_sheet_and_share_count_add_up():
    index = facts.store()["index"]
    for (ticker, metric, year), f in index.items():
        parts = [index.get((ticker, m, year)) for m in ("liabilities", "equity")]
        if metric == "assets" and all(parts):
            gap = f["value"] - sum(p["value"] for p in parts)
            assert abs(gap) <= f["value"] * (.015 if ticker == "TSLA" else 1e-6), (ticker, year, gap)  # Tesla còn phần của cổ đông thiểu số
        if metric == "eps" and (ticker, "eps", year - 1) in index:
            shares = [index[ticker, "net_income", y]["value"] / index[ticker, "eps", y]["value"] for y in (year, year - 1)]
            assert .8 < shares[0] / shares[1] < 1.35 or (ticker, year) == ("NVDA", 2025), (ticker, year, shares)
