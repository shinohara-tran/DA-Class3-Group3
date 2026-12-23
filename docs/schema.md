# Schema JSON và quy ước Topic Redpanda (Task C02)

Tài liệu này chốt tên topic, cấu hình partition, message key và cấu trúc JSON cho toàn bộ luồng dữ liệu **Phần III**.

Quy ước chung tuân theo `docs/DECISIONS.md`:
- **5 cặp coin (`symbol`):** `BTC/USD`, `ETH/USD`, `SOL/USD`, `LTC/USD`, `DOGE/USD` (viết đúng ký hiệu Alpaca, có dấu `/`).
- **Đơn vị giá:** USD (`float`).
- **Thời gian:** Lưu và truyền theo **UTC** chuẩn ISO 8601 (`YYYY-MM-DDTHH:MM:SSZ` hoặc kèm mili-giây `YYYY-MM-DDTHH:MM:SS.fffZ`). Chỉ đổi sang `GMT+7` khi hiển thị trên Dashboard và trong báo cáo.
- **Định dạng message:** JSON phẳng (flat), mã hóa UTF-8, thuận tiện cho PyFlink (`format = 'json'`) và Python consumer.

---

## 1. Danh sách Topic Redpanda

| STT | Tên Topic | Partitions | Message Key | Producer | Consumer |
| :-: | :--- | :-: | :--- | :--- | :--- |
| 1 | `crypto.trades` | 5 | `symbol` | `part3/producer.py`, `part3/replay.py` (Bình) | PyFlink (Huy Hoàng), `part3/record.py` (Bình) |
| 2 | `crypto.ohlcv` | 5 | `symbol` | `part3/flink_ohlcv.py` (Huy Hoàng) | `part3/dashboard.py` (Tùng) |
| 3 | `crypto.alerts` | 5 | `symbol` | `part3/flink_alerts.py` (Huy Hoàng) | `part3/dashboard.py` (Tùng) |
| 4 | `news.raw` | 3 | `news_id` | `part3/news_producer.py` (Trần Hoàng) | `part3/sentiment.py` (Trần Hoàng) |
| 5 | `news.sentiment` | 3 | `news_id` | `part3/sentiment.py` (Trần Hoàng) | `part3/dashboard.py` (Tùng) |

> Dùng `symbol` làm message key cho nhóm topic `crypto.*` để mọi bản tin của cùng một coin luôn đi vào đúng 1 partition, bảo toàn thứ tự thời gian khi PyFlink xử lý event-time và watermark.

---

## 2. Chi tiết Schema từng Topic

### 2.1. `crypto.trades`
Dữ liệu khớp lệnh (trade) và bar 1 phút theo thời gian thực từ Alpaca `CryptoDataStream`.
- *Lưu ý cho PyFlink (III08):* lọc `event_type == "trade"` khi gom tumbling window `1s`, `5s`, `1m`.

| Trường | Kiểu | Bắt buộc | Mô tả |
| :--- | :--- | :---: | :--- |
| `event_type` | `string` | Có | `"trade"`, `"bar_1m"` hoặc `"heartbeat"` (NIII-2: nhịp thời gian mỗi giây cho từng coin, `price` và `size` là `null`; chỉ để Flink chốt nến đúng giờ, nơi đọc khác phải bỏ qua) |
| `symbol` | `string` | Có | Mã cặp coin theo Alpaca (VD: `"BTC/USD"`) |
| `price` | `float` | Có | Giá khớp lệnh (USD); với `bar_1m` là giá đóng cửa (`close`) |
| `size` | `float` | Có | Khối lượng khớp (đơn vị coin); với `bar_1m` là `volume` |
| `timestamp` | `string` | Có | Thời điểm phát sinh sự kiện trên sàn (UTC ISO 8601 — dùng làm event time) |
| `trade_id` | `string` | Không | Mã lệnh từ Alpaca (`null` nếu là `bar_1m`) |
| `taker_side` | `string` | Không | `"B"` (Buy) hoặc `"S"` (Sell) (`null` nếu là `bar_1m`) |
| `ingested_at` | `string` | Có | Thời điểm producer đẩy bản tin vào Redpanda (UTC ISO 8601, dùng đo độ trễ III10) |

**Ví dụ JSON (`trade`):**
```json
{
  "event_type": "trade",
  "symbol": "BTC/USD",
  "price": 98450.25,
  "size": 0.015,
  "timestamp": "2026-12-15T08:30:01.120Z",
  "trade_id": "123456789",
  "taker_side": "B",
  "ingested_at": "2026-12-15T08:30:01.210Z"
}
```

---

### 2.2. `crypto.ohlcv`
Nến OHLCV, số lượng lệnh và VWAP do PyFlink tổng hợp theo tumbling window (`1s`, `5s`, `1m`).

| Trường | Kiểu | Bắt buộc | Mô tả |
| :--- | :--- | :---: | :--- |
| `symbol` | `string` | Có | Mã cặp coin |
| `window` | `string` | Có | Khung thời gian: `"1s"`, `"5s"`, hoặc `"1m"` |
| `window_start` | `string` | Có | Thời điểm bắt đầu cửa sổ (UTC ISO 8601) |
| `window_end` | `string` | Có | Thời điểm kết thúc cửa sổ (UTC ISO 8601) |
| `open` | `float` | Có | Giá mở cửa trong cửa sổ (USD) |
| `high` | `float` | Có | Giá cao nhất trong cửa sổ (USD) |
| `low` | `float` | Có | Giá thấp nhất trong cửa sổ (USD) |
| `close` | `float` | Có | Giá đóng cửa trong cửa sổ (USD) |
| `volume` | `float` | Có | Tổng khối lượng giao dịch trong cửa sổ |
| `trade_count` | `integer` | Có | Tổng số lệnh khớp trong cửa sổ |
| `vwap` | `float` | Có | Giá trung bình gia quyền theo khối lượng ($\sum P_i V_i / \sum V_i$) |
| `processed_at` | `string` | Có | Thời điểm Flink xuất bản tin (UTC ISO 8601, dùng đo độ trễ III10) |

**Ví dụ JSON:**
```json
{
  "symbol": "BTC/USD",
  "window": "1m",
  "window_start": "2026-12-15T08:30:00Z",
  "window_end": "2026-12-15T08:31:00Z",
  "open": 98450.25,
  "high": 98510.00,
  "low": 98410.50,
  "close": 98495.00,
  "volume": 3.42,
  "trade_count": 48,
  "vwap": 98468.12,
  "processed_at": "2026-12-15T08:31:00.350Z"
}
```

---

### 2.3. `crypto.alerts`
Cảnh báo biến động bất thường do PyFlink phát ra khi $|log\_return| > 3\sigma$ trên cửa sổ trượt.

| Trường | Kiểu | Bắt buộc | Mô tả |
| :--- | :--- | :---: | :--- |
| `symbol` | `string` | Có | Mã cặp coin |
| `timestamp` | `string` | Có | Thời điểm phát hiện bất thường (UTC ISO 8601) |
| `window` | `string` | Có | Khung nến phát hiện (`"1s"`, `"5s"`, `"1m"`) |
| `price` | `float` | Có | Giá đóng cửa tại thời điểm cảnh báo (USD) |
| `log_return` | `float` | Có | Lợi suất log hiện tại $\ln(P_t / P_{t-1})$ |
| `rolling_std` | `float` | Có | Độ lệch chuẩn ($\sigma$) của log-return trên cửa sổ trượt |
| `z_score` | `float` | Có | Tỷ số `log_return / rolling_std` |
| `threshold` | `float` | Có | Ngưỡng cảnh báo (mặc định `3.0`) |
| `direction` | `string` | Có | `"spike_up"` nếu `z_score > 0`, `"drop_down"` nếu `z_score < 0` |
| `message` | `string` | Có | Chuỗi mô tả ngắn để hiển thị trực tiếp lên Dashboard |

**Ví dụ JSON:**
```json
{
  "symbol": "SOL/USD",
  "timestamp": "2026-12-15T08:35:00Z",
  "window": "1m",
  "price": 225.80,
  "log_return": 0.0142,
  "rolling_std": 0.0038,
  "z_score": 3.74,
  "threshold": 3.0,
  "direction": "spike_up",
  "message": "SOL/USD tang dot bien +1.42% (z = +3.74 sigma)"
}
```

---

### 2.4. `news.raw`
Tin tức tài chính/crypto thô thu thập từ **Alpaca News API** (REST lấy lịch sử & WebSocket stream real-time) — có thể bổ sung nguồn dự phòng từ **RSS** (CoinDesk, Cointelegraph) nếu coin nhỏ ít tin.

| Trường | Kiểu | Bắt buộc | Mô tả |
| :--- | :--- | :---: | :--- |
| `news_id` | `string` | Có | ID bài viết từ Alpaca News (hoặc hash URL nếu lấy từ RSS, dùng chống trùng lặp) |
| `title` | `string` | Có | Tiêu đề bài báo (`headline` từ Alpaca — đầu vào chính cho FinBERT) |
| `summary` | `string` | Không | Tóm tắt ngắn bài báo (nếu có, có thể là chuỗi rỗng `""`) |
| `url` | `string` | Có | Đường dẫn tới tin gốc (bắt buộc hiển thị trên Dashboard theo U01) |
| `source` | `string` | Có | Tên nguồn tin (VD: `"benzinga"`, `"coindesk"`, `"cointelegraph"`) |
| `author` | `string` | Không | Tác giả bài viết (`null` nếu nguồn không cung cấp) |
| `published_at` | `string` | Có | Thời điểm đăng tin (`created_at` từ Alpaca, chuẩn UTC ISO 8601) |
| `symbols` | `array<string>` | Có | Danh sách coin liên quan đã chuẩn hóa về 5 mã của nhóm (VD: `["BTC/USD", "ETH/USD"]`) |
| `fetched_at` | `string` | Có | Thời điểm producer nhận và đẩy tin vào Redpanda (UTC ISO 8601) |

**Ví dụ JSON:**
```json
{
  "news_id": "41829305",
  "title": "Bitcoin surges past $98,000 as institutional inflows hit record high",
  "summary": "Spot BTC ETFs recorded net inflows for the fifth consecutive trading session.",
  "url": "https://www.benzinga.com/markets/cryptocurrency/26/12/41829305/...",
  "source": "benzinga",
  "author": "Benzinga Crypto Desk",
  "published_at": "2026-12-15T08:25:00Z",
  "symbols": ["BTC/USD"],
  "fetched_at": "2026-12-15T08:25:02Z"
}
```

---

### 2.5. `news.sentiment`
Kết quả chấm cảm xúc bằng mô hình FinBERT (`ProsusAI/finbert`) từ topic `news.raw`.

| Trường | Kiểu | Bắt buộc | Mô tả |
| :--- | :--- | :---: | :--- |
| `news_id` | `string` | Có | ID bài viết (khớp `news.raw`) |
| `title` | `string` | Có | Tiêu đề bài báo |
| `summary` | `string` | Không | Tóm tắt ngắn bài báo |
| `url` | `string` | Có | Link tin gốc (hiển thị trên Dashboard theo U01) |
| `source` | `string` | Có | Tên nguồn tin |
| `published_at` | `string` | Có | Thời điểm đăng tin (UTC ISO 8601) |
| `symbols` | `array<string>` | Có | Danh sách coin liên quan |
| `label` | `string` | Có | Nhãn dự đoán: `"positive"`, `"negative"`, hoặc `"neutral"` |
| `score` | `float` | Có | Điểm cảm xúc liên tục trong `[-1.0, 1.0]`, tính bằng `prob_positive - prob_negative` |
| `prob_positive` | `float` | Có | Xác suất lớp `positive` |
| `prob_negative` | `float` | Có | Xác suất lớp `negative` |
| `prob_neutral` | `float` | Có | Xác suất lớp `neutral` |
| `scored_at` | `string` | Có | Thời điểm FinBERT chấm xong (UTC ISO 8601) |

**Ví dụ JSON:**
```json
{
  "news_id": "41829305",
  "title": "Bitcoin surges past $98,000 as institutional inflows hit record high",
  "summary": "Spot BTC ETFs recorded net inflows for the fifth consecutive trading session.",
  "url": "https://www.benzinga.com/markets/cryptocurrency/26/12/41829305/...",
  "source": "benzinga",
  "published_at": "2026-12-15T08:25:00Z",
  "symbols": ["BTC/USD"],
  "label": "positive",
  "score": 0.91,
  "prob_positive": 0.93,
  "prob_negative": 0.02,
  "prob_neutral": 0.05,
  "scored_at": "2026-12-15T08:25:04Z"
}
```
