# Chạy phần sentiment (III12–III15)

Chạy từ thư mục gốc repo, đã có `.env` với key Alpaca và đã `pip install -r part3/requirements.txt`. Lần đầu chạy, FinBERT (khoảng 440 MB) và CryptoBERT (khoảng 500 MB) sẽ tự tải từ Hugging Face.

## 1. Lấy tin lịch sử và chấm điểm (cho III14, III15)

```bash
python part3/news_producer.py --backfill-start 2025-01-01 --no-kafka   # -> data/raw/news_raw.jsonl
python part3/sentiment.py --file data/raw/news_raw.jsonl              # -> data/raw/news_sentiment.jsonl
```

Alpaca gần như không gắn mã crypto cho tin, nên lệnh đầu lấy toàn bộ tin rồi lọc bằng từ khoá trong tiêu đề (Bitcoin, Ethereum, Solana, Litecoin, Dogecoin và mã BTC, ETH, SOL, LTC). Tên trùng mã nhưng không phải coin (LTC Properties, SOL S.p.A., ETH Zurich...) bị loại bằng danh sách `LOOKALIKE` trong `news_producer.py`. Lấy 2 năm mất khoảng 30–60 phút. Hai lệnh đều chạy lại được: tin đã lấy hoặc đã chấm sẽ không bị lặp. Xem log của lệnh đầu để biết mỗi tháng có bao nhiêu tin. Nếu LTC hoặc DOGE gần như không có tin thì báo nhóm để tính phương án RSS.

## 2. So FinBERT với CryptoBERT (III14)

```bash
python part3/compare_sentiment_models.py --sample      # -> data/labels/sentiment_labels_100.csv
# mở file CSV, điền cột label: positive / neutral / negative
python part3/compare_sentiment_models.py --evaluate
```

Kết quả: `report/bang_3_4_so_sanh_finbert_cryptobert.csv` (accuracy, macro-F1, kappa) và `report/bang_3_5_ma_tran_nham_lan.csv`. Gán nhãn trước khi xem dự đoán của 2 model, để nhãn tay không bị ảnh hưởng.

## 3. Tương quan sentiment và lợi suất (III15)

Cần `data/history.sqlite` (Bình chạy `part3/fetch_history.py`, gửi qua Drive).

```bash
python part3/sentiment_leadlag.py
```

Kết quả:
- `data/processed/sentiment_hourly.csv`: đặc trưng sentiment theo coin theo giờ. Gửi file này cho Huy Hoàng làm III17.
- `report/bang_3_6_leadlag.csv` và `report/hinh_3_4_leadlag.png`: tương quan Pearson, Spearman ở độ trễ −3 đến +3 giờ.

## 4. Chạy real-time cho demo

Mỗi lệnh một cửa sổ terminal, sau khi `docker compose up -d`:

```bash
python part3/news_producer.py --live   # Alpaca News -> news.raw
python part3/sentiment.py --stream     # news.raw -> FinBERT -> news.sentiment
```

Tin crypto trên Alpaca không ra từng giây, có khi vài chục phút mới có một tin crypto, nên lúc demo nên mở Redpanda Console (http://localhost:8080) cho thầy xem các tin đã có trong `news.sentiment`.

## Test logic

```bash
python -m pytest part3/test_sentiment_pipeline.py -q
```
