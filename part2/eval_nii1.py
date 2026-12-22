"""NII-1: chạy 10 câu II06 hai lần (trước: tìm như cũ; sau: dịch + lọc công ty) và ghi bảng so sánh.

    python part2/eval_nii1.py            # cần API hybrid search (8016) và Ollama đang chạy
Kết quả: part2/evidence/NII1_truoc_sau.csv (+ .json đầy đủ câu trả lời để chấm điểm 0-2).
"""
import csv
from dataclasses import asdict
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parent))
from rag import ask  # noqa: E402

HERE = Path(__file__).parent
OUT = HERE / 'evidence' / 'NII1_truoc_sau'


def main(k=3, method='sparse_dense'):
    questions = list(csv.DictReader(open(HERE / 'eval_questions.csv', encoding='utf-8-sig')))
    rows, full = [], []
    for q in questions:
        expected = {t.strip() for t in q['company'].split(',')}
        for label, smart in (('truoc', False), ('sau', True)):
            r = ask(q['question'], k, method, smart=smart, periods=False)  # tắt NII-3 để chỉ đo NII-1
            got = [s.ticker for s in r.sources]
            rows.append({'id': q['id'], 'lan': label, 'mode': r.mode, 'cong_ty_nhan_ra': ','.join(r.tickers),
                         'cau_dung_de_tim': r.search_query, 'ticker_cac_doan': ','.join(got),
                         'ti_le_dung_cong_ty': round(sum(t in expected for t in got) / len(got), 2) if got else 0,
                         'du_cong_ty': all(t in got for t in expected),
                         'status': r.status, 'trich_dan': ','.join(r.citations)})
            full.append({'id': q['id'], 'lan': label, **asdict(r)})
            print(rows[-1])
    OUT.parent.mkdir(exist_ok=True)
    with open(OUT.with_suffix('.csv'), 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    OUT.with_suffix('.json').write_text(json.dumps(full, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Đã ghi', OUT.with_suffix('.csv'))


if __name__ == '__main__':
    main()
