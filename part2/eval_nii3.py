"""NII-3: hỏi 8 câu có số/năm viết lộn xộn hai lần (trước: tắt NII-3; sau: bật) và ghi bảng so sánh.

    python part2/eval_nii3.py                # cần API hybrid search (8016) và Ollama
    python part2/eval_nii3.py --chi-tim      # chỉ đo phần tìm đoạn, không cần Ollama
Kết quả: part2/evidence/NII3_truoc_sau.csv
"""
import argparse
import csv
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
import rag  # noqa: E402

OUT = Path(__file__).parent / 'evidence' / 'NII3_truoc_sau.csv'
# (câu hỏi, các năm đúng, số phải có trong đoạn/câu trả lời). Danh sách số rỗng: kho không có năm này, đúng là phải từ chối.
CASES = [
    ('What were Apple total net sales in FY23?', [2023], ['383,285']),
    ('Doanh thu thuần của Apple năm tài chính 2023 có phải 383,3 tỷ USD không?', [2023], ['383,285']),
    ("What was Microsoft's total revenue in FY'24?", [2024], ['245,122']),
    ('Was Tesla total revenue $81.46B in 2022?', [2022], ['81,462']),
    ('Doanh thu của Tesla năm 2022 có phải 96,8 tỷ USD không?', [2022], ['81,462']),
    ('NVIDIA total revenue fiscal 2023', [2023], ['26,974']),
    ('Compare AMD total net revenue in 2022 and 2023', [2022, 2023], ['23,601', '22,680']),
    ('What were Apple total net sales in FY19?', [2019], []),
]


def main(k, method, search_only):
    if search_only:
        rag.generate = lambda *a, **kw: ('', [], 'khong_goi_llm')
    rows = []
    for q, years, figures in CASES:
        for label, on in (('truoc', False), ('sau', True)):
            r = rag.ask(q, k, method, periods=on)
            periods = [s.period for s in r.sources]
            text = '\n'.join(s.text for s in r.sources)
            rows.append({'cau_hoi': q, 'lan': label, 'nam_dung': ','.join(f'FY{y}' for y in years),
                         'cau_sau_chuan_hoa': r.normalized, 'ky_cac_doan': ','.join(periods),
                         'so_doan_dung_nam': f"{sum(p in {f'FY{y}' for y in years} for p in periods)}/{len(periods)}",
                         'doan_co_so_dung': all(f in text for f in figures) if figures else 'N/A',
                         'trang_thai': r.status, 'tra_loi': r.answer.replace('\n', ' '), 'ghi_chu': r.figure_note or r.year_note})
            print({x: rows[-1][x] for x in ('cau_hoi', 'lan', 'ky_cac_doan', 'so_doan_dung_nam', 'doan_co_so_dung', 'trang_thai')})
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT, 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    print('Đã ghi', OUT)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--k', type=int, default=3)
    parser.add_argument('--method', default='sparse_dense')
    parser.add_argument('--chi-tim', action='store_true')
    args = parser.parse_args()
    main(args.k, args.method, args.chi_tim)
