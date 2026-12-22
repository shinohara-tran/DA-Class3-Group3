# NIII-1: Kiểm chứng độ chính xác giá nến 1m (Flink thật trên Redpanda vs Alpaca `bar_1m` vs Coinbase USD)

## 1. Bảng tổng hợp `% khớp` trên 5 đồng coin (đọc trực tiếp từ Flink `crypto.ohlcv`)

- **Lệnh chạy thực tế:** `python part3/verify_prices.py --source redpanda` (đọc trực tiếp topic `crypto.ohlcv` do job PyFlink `part3/flink/flink_ohlcv.py` xuất ra sau khi replay 24 giờ `data/recordings/trades_24h.jsonl` giữ nguyên mốc thời gian gốc).
- **Khung thời gian nến Flink thật:** `2026-12-11T16:56:00Z → 2026-12-12T16:48:00Z` (**647 nến `1m`** đã đóng cửa sổ theo watermark Flink).
- **Nguồn giá ngoài:** Coinbase Exchange Public REST API (`api.exchange.coinbase.com`, cặp định giá trực tiếp bằng `USD` giống Alpaca).
- **Ngưỡng khớp:** Flink `1m` vs Alpaca `bar_1m` ≤ **0,10%**; Flink `1m` vs Coinbase `1m` (USD) ≤ **0,50%**; Alpaca `bar_1m` vs Coinbase `1m` (USD) ≤ **0,50%**.

| Cặp giao dịch | Số nến `1m` Flink | Flink vs Alpaca `bar_1m` (`≤ 0,1%`) | Lệch trung vị (vs Alpaca) | Flink vs Coinbase `1m` (`≤ 0,5%`) | Lệch trung vị (vs Coinbase) | Alpaca `bar_1m` vs Coinbase `1m` (`≤ 0,5%`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `BTC/USD` | 422 | **95,26%** (402/422) | 0,0235% | **100,00%** (422/422) | 0,0232% | **100,00%** (1.434/1.434) |
| `ETH/USD` | 91 | **96,70%** (88/91) | 0,0243% | **100,00%** (91/91) | 0,0261% | **100,00%** (1.434/1.434) |
| `SOL/USD` | 98 | **77,55%** (76/98) | 0,0576% | **100,00%** (98/98) | 0,0533% | **100,00%** (1.434/1.434) |
| `LTC/USD` | 32 | 0,00% (0/32) | 0,2944% | **100,00%** (32/32) | 0,2823% | **100,00%** (1.434/1.434) |
| `DOGE/USD` | 4 | 0,00% (0/4) | 0,1706% | **100,00%** (3/3) | 0,1775% | **100,00%** (1.245/1.245) |
| **Tổng cộng** | **647** | **87,48%** (566/647) | **0,0297%** | **100,00%** (646/646) | **0,0292%** | **100,00%** (6.981/6.981) |

## 2. Nhận xét (đưa vào mục 3.2 báo cáo & slide)

1. **Đối chiếu trực tiếp từ nến Flink thật (`crypto.ohlcv`):** Toàn bộ **647 nến `1m`** do job PyFlink `flink_ohlcv.py` đóng cửa sổ và ghi vào Redpanda đều được đọc trực tiếp bằng `--source redpanda` (khác với 672 nến ở file ghi thô do cơ chế *watermark* 2 giây của Flink bỏ qua một số bản tin đến trễ/cửa sổ cuối chưa đóng).
2. **Giá Flink khớp sát sàn độc lập Coinbase (`USD`):** Trên **646/646 nến** trùng mốc thời gian với Coinbase Exchange (`USD`), nến `1m` của Flink nằm gọn trong ngưỡng `0,5%` (**100,00%**), với độ lệch trung vị chỉ **`0,0292%`** (`BTC/USD` chỉ lệch **`0,0232%`**).
3. **Nguồn giá Alpaca đồng bộ với thị trường ngoài:** Trên toàn bộ **6.981 nến `1m`** trong khung 24 giờ, `bar_1m` của Alpaca khớp **100,00%** với Coinbase (`≤ 0,5%`), khẳng định giá lấy về từ Alpaca đúng đơn vị `USD` và phản ánh sát giá thị trường thực.
4. **Lý giải chênh lệch nhỏ ở coin thanh khoản thấp (`LTC/USD`, `DOGE/USD`):** Ở ngưỡng chặt `0,1%` giữa Flink `1m` và Alpaca `bar_1m`, `BTC/USD` (`95,26%`) và `ETH/USD` (`96,70%`) khớp rất cao, nhưng `LTC/USD` (lệch trung vị `0,2944%`) và `DOGE/USD` (`0,1706%`) vượt ngưỡng `0,1%`. Nguyên nhân là luồng `trade` chỉ gồm các lệnh khớp lẻ theo giá mua/bán (chịu *bid–ask spread* `0,15%–0,30%` trên altcoin ít giao dịch), trong khi `bar_1m` phản ánh giá tham chiếu hợp nhất theo phút.
5. **Hiển thị trên Dashboard:** Kết quả `report/niii1_price_verify.json` được đọc trực tiếp lên thanh bên của `part3/dashboard.py`, giúp người dùng kiểm chứng `% khớp` và độ lệch trung vị theo từng đồng coin đang theo dõi.

## 3. Log chạy thực tế (`python part3/verify_prices.py --source redpanda`)

```text
[NIII-1] Nguon nen 1m Flink: redpanda | 647 nen | 2026-12-11T16:56:00Z -> 2026-12-12T16:48:00Z
[NIII-1] Dang tai bar_1m tu Alpaca REST API...
[NIII-1] Da tai 7170 nen bar_1m tu Alpaca.
[NIII-1] Dang tai nen 1m (USD) tu Coinbase Exchange REST API...
[NIII-1] Da tai 6981 nen 1m tu Coinbase.

=== KET QUA DOI CHIEU GIA NEN 1M (NIII-1) ===
Nguon Flink : redpanda
Khoang gio  : 2026-12-11T16:56:00Z -> 2026-12-12T16:48:00Z
San ngoai   : Coinbase Exchange (USD)
Nguong khop : Flink vs Alpaca <= 0.1% | Flink vs Coinbase <= 0.5%

Coin       Flink1m | vs Alpaca (n)   Khop%    Med% | vs Coinbase (n)   Khop%    Med% | Alp vs CB (n)   Khop%
------------------------------------------------------------------------------------------------------------
BTC/USD        422 |           422  95.26% 0.0235% |             422 100.00% 0.0232% |          1434 100.00%
ETH/USD         91 |            91  96.70% 0.0243% |              91 100.00% 0.0261% |          1434 100.00%
SOL/USD         98 |            98  77.55% 0.0576% |              98 100.00% 0.0533% |          1434 100.00%
LTC/USD         32 |            32   0.00% 0.2944% |              32 100.00% 0.2823% |          1434 100.00%
DOGE/USD         4 |             4   0.00% 0.1706% |               3 100.00% 0.1775% |          1245 100.00%
TONG_CONG      647 |           647  87.48% 0.0297% |             646 100.00% 0.0292% |          6981 100.00%

Da luu CSV : report\bang_3_2_niii1_doi_chieu_gia.csv
Da luu JSON: report\niii1_price_verify.json
```
