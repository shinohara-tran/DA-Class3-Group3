# Tiểu luận Phân tích dữ liệu tài chính quy mô lớn (Lớp 3, Nhóm 3)

Thành viên: Trần Hoàng (nhóm trưởng), Bình, Huy Hoàng, Tùng. Hạn nộp: trước 25/12/2026.

## Nội dung

| Phần | Nội dung | Thư mục |
| --- | --- | --- |
| I | Vector embedding: embed tên thành viên và 3 tên ngẫu nhiên, cosine similarity, PCA 2D/3D, tìm tên gần nhất | `part1/` |
| II | RAG hỏi đáp tài liệu tài chính (chỉ văn bản), giao diện Streamlit | `part2/` |
| III | Giá 5 crypto gần thời gian thực (Alpaca → Redpanda → Flink), phân tích cảm xúc tin tức (Alpaca News API + FinBERT, so sánh với CryptoBERT), dự báo, dashboard Streamlit | `part3/` |

Quy ước chung (coin, topic, thời gian, đặt tên, git): [docs/DECISIONS.md](docs/DECISIONS.md).

## Chuẩn bị

Cần Python 3.11. Phần II cần thêm Ollama, Phần III cần thêm Docker Desktop. Mọi lệnh chạy từ thư mục gốc của dự án (PowerShell).

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

## Phần I: tên người thành vector

```powershell
pip install -r part1/requirements.txt
streamlit run part1/app.py
```

Mở http://localhost:8501. Lần đầu app tải mô hình all-MiniLM-L6-v2 (khoảng 23 MB) từ Hugging Face, và mô hình đa ngữ (khoảng 118 MB) khi bấm chọn. Những lần sau dùng bản đã tải, không cần mạng. Nhập một tên bất kỳ để xem cosine với bốn thành viên và vị trí trong không gian 2D, 3D. Bản notebook: `part1/embedding.ipynb`.

## Phần II: hỏi đáp báo cáo tài chính

```powershell
pip install -r part2/requirements.txt
streamlit run part2/app.py
```

Câu hỏi về con số cả năm (doanh thu, lợi nhuận, EPS, tài sản, biên lợi nhuận... của 13 công ty) trả lời được ngay, không cần dịch vụ nào khác: app tra bảng `part2/facts.json`, mỗi số kèm dòng gốc trong báo cáo.

Câu hỏi khác (rủi ro, chiến lược, nguyên nhân) cần hai dịch vụ:

1. Ollama: cài từ https://ollama.com, rồi `ollama pull qwen2.5:3b`.
2. API tìm kiếm của đồ án trước, repo [BTL-th-y-Hi-u](https://github.com/shinohara-tran/BTL-th-y-Hi-u). Làm theo mục "Nạp bộ dữ liệu cuối" trong README của repo đó, sau đó chạy `python -m hybrid_search.cli serve --port 8016`. Nếu đã có sẵn container Qdrant của nhóm thì dùng `part2/start_search_backend.ps1`.

Muốn hỏi tài liệu của mình, chọn "Tệp của bạn" rồi tải lên một tệp PDF, DOCX hoặc TXT. Phần này chỉ cần Ollama: app tự đọc tệp, cắt đoạn và tìm bằng BM25. PDF scan không có lớp chữ thì chưa đọc được.

Đo thời gian và lưu câu trả lời của bộ đánh giá: `python part2/measure_speed.py`. Tạo lại bảng số liệu từ kho: `python part2/build_facts.py <đường dẫn chunks.jsonl>`.

## Phần III: giá crypto và cảm xúc tin tức

Lấy khoá Alpaca miễn phí (Paper Trading), chép `.env.example` thành `.env` rồi điền khoá vào.

```powershell
pip install -r part3/requirements.txt -r part3/requirements_dashboard.txt
docker compose up -d
docker compose -f part3/flink/docker-compose.yml up -d --build
docker compose -f part3/flink/docker-compose.yml exec jobmanager flink run -d -py /opt/part3/flink/flink_ohlcv.py
docker compose -f part3/flink/docker-compose.yml exec jobmanager flink run -d -py /opt/part3/flink/flink_alerts.py
```

Mỗi lệnh sau một cửa sổ terminal:

```powershell
python part3/producer.py                # giá trực tiếp
python part3/news_producer.py --live    # tin trực tiếp
python part3/sentiment.py --stream      # FinBERT chấm điểm tin, lần đầu tải khoảng 440 MB
streamlit run part3/dashboard.py
```

Khi thị trường vắng lệnh có thể phát lại một ngày đã ghi thay cho `producer.py`:

```powershell
python part3/record.py --backfill-hours 24
python part3/replay.py --speed 10
```

Dừng: `docker compose -f part3/flink/docker-compose.yml down`, rồi `docker compose down`. Trang Flink ở http://localhost:8081, Redpanda Console ở http://localhost:8080, chỉ mở được từ máy đang chạy.

Phần tương quan và dự báo: [docs/sentiment_runbook.md](docs/sentiment_runbook.md) và `part3/forecast.ipynb` (cần `data/history.sqlite`, tạo bằng `python part3/fetch_history.py`).

## Kiểm thử

```powershell
pip install pytest
pytest -q part1
pytest -q part2
pytest -q part3
```
