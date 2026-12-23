"""Đo thời gian và lưu câu trả lời của 10 câu đánh giá cùng 6 câu ngoài bộ, trên máy đang chạy đủ dịch vụ.

    python part2/measure_speed.py        # cần API hybrid search (8016) và Ollama đang chạy
Kết quả: part2/evidence/toc_do.csv (thời gian) và part2/evidence/toc_do.json (câu trả lời, đoạn nguồn để chấm 0-2).
"""
import csv
from dataclasses import asdict
import json
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).parent))
from rag import ask, warm_up  # noqa: E402

HERE = Path(__file__).parent
NGOAI_BO = ['Doanh thu và lợi nhuận ròng của NVIDIA năm 2025', 'Công ty nào có doanh thu cao nhất năm 2024?', 'Doanh thu Samsung năm 2023 là bao nhiêu?',
            'Why did Intel lose money in 2024?', 'Tesla phụ thuộc vào Elon Musk như thế nào?', 'AMD cạnh tranh với NVIDIA ra sao?']

if __name__ == '__main__':
    start = time.perf_counter()
    warm_up()
    print(f'Nạp mô hình: {time.perf_counter()-start:.1f} giây')
    questions = [(r['id'], r['question']) for r in csv.DictReader(open(HERE/'eval_questions.csv', encoding='utf-8-sig'))]
    questions += [(f'N{i}', q) for i, q in enumerate(NGOAI_BO, 1)]
    rows, full = [], []
    for name, question in questions:
        start = time.perf_counter()
        try:
            r = ask(question, 4)
        except Exception as exc:  # một câu lỗi vẫn đo tiếp các câu còn lại
            print(name, type(exc).__name__, exc)
            continue
        rows.append({'id': name, 'cau_hoi': question, 'giay': round(time.perf_counter()-start, 2), 'tim': r.retrieval_seconds, 'viet': r.generation_seconds,
                     'cach_tra_loi': r.mode, 'trang_thai': r.status, 'trich_dan': ','.join(r.citations)})
        full.append({'id': name, **asdict(r)})
        print(f"{name:4}{rows[-1]['giay']:7.2f} giây  {r.status:22}{question}")
    if not rows:
        sys.exit('Không câu nào chạy được: kiểm tra API 8016 và Ollama.')
    with open(HERE/'evidence/toc_do.csv', 'w', encoding='utf-8-sig', newline='') as f:
        w = csv.DictWriter(f, fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
    (HERE/'evidence/toc_do.json').write_text(json.dumps(full, ensure_ascii=False, indent=2), encoding='utf-8')
    print('Đã ghi part2/evidence/toc_do.csv và toc_do.json')
