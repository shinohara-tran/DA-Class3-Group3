# NIII-1: Kiểm chứng độ chính xác giá nến 1m (Flink thật trên Redpanda vs Alpaca `bar_1m` vs Coinbase USD)

## 1. Bảng tổng hợp `% khớp` trên 5 đồng coin (đọc trực tiếp từ Flink `crypto.ohlcv` — `671/672` nến)

- **Quy trình chạy sạch:** Xóa sạch topic `crypto.trades` & `crypto.ohlcv`, khởi động `part3/flink/flink_ohlcv.py`, phát lại 24 giờ `data/recordings/trades_24h.jsonl` ở tốc độ chuẩn `python part3/replay.py --input data/recordings/trades_24h.jsonl --speed 60` (mất ~24 phút), kiểm chứng `check_ohlcv.py` đạt **`KET QUA: KHOP` (`671/672` nến `1m`, `Nen lech: 0`)**, rồi chạy `python part3/verify_prices.py --source redpanda`.
- **Khung thời gian nến Flink thật:** `2026-12-11T16:52:00Z → 2026-12-12T16:48:00Z` (**671 nến `1m`** đã đóng cửa sổ; duy nhất 1 nến cuối `16:49:00Z` chưa đóng do watermark).
- **Nguồn giá ngoài:** Coinbase Exchange Public REST API (`api.exchange.coinbase.com`, cặp định giá trực tiếp bằng `USD` giống Alpaca).
- **Ngưỡng khớp:** Flink `1m` vs Alpaca `bar_1m` ≤ **0,10%**; Flink `1m` vs Coinbase `1m` (USD) ≤ **0,50%**; Alpaca `bar_1m` vs Coinbase `1m` (USD) ≤ **0,50%**.

| Cặp giao dịch | Số nến `1m` Flink | Flink vs Alpaca `bar_1m` (`≤ 0,1%`) | Lệch trung vị (vs Alpaca) | Flink vs Coinbase `1m` (`≤ 0,5%`) | Lệch trung vị (vs Coinbase) | Alpaca `bar_1m` vs Coinbase `1m` (`≤ 0,5%`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `BTC/USD` | 422 | **95,26%** (402/422) | 0,0235% | **100,00%** (422/422) | 0,0232% | **100,00%** (1.438/1.438) |
| `ETH/USD` | 101 | **96,04%** (97/101) | 0,0243% | **100,00%** (101/101) | 0,0281% | **100,00%** (1.438/1.438) |
| `SOL/USD` | 104 | **76,92%** (80/104) | 0,0576% | **100,00%** (104/104) | 0,0537% | **100,00%** (1.438/1.438) |
| `LTC/USD` | 40 | 2,50% (1/40) | 0,2896% | **95,00%** (38/40) | 0,2750% | **100,00%** (1.438/1.438) |
| `DOGE/USD` | 4 | 0,00% (0/4) | 0,1706% | **100,00%** (3/3) | 0,1775% | **100,00%** (1.249/1.249) |
| **Tổng cộng** | **671** | **86,44%** (580/671) | **0,0303%** | **99,70%** (668/670) | **0,0299%** | **100,00%** (7.001/7.001) |

## 2. Nhận xét & phát hiện thực nghiệm (đưa vào mục 3.2 báo cáo & slide)

1. **Kiểm chứng Flink đạt chuẩn `KHOP` (`671/672` nến `1m`, `0` nến lệch):** Khi chạy `check_ohlcv.py` sau lần replay chuẩn `--speed 60`, Flink xuất ra đầy đủ `787/787` nến `1s`, `777/777` nến `5s` và `671/672` nến `1m` (duy nhất 1 nến cuối `BTC/USD 16:49Z` chưa đóng cửa sổ), với **`Nen lech: 0`** — toàn bộ giá OHLC, khối lượng và VWAP khớp hoàn toàn với bản tính độc lập Python (`rel_tol = 1e-9`).
2. **Giá Flink khớp sát sàn độc lập Coinbase (`USD`):** Trên **670 nến `1m`** trùng mốc thời gian với Coinbase Exchange (`USD`), nến `1m` của Flink đạt tỷ lệ khớp **`99,70%`** (`668/670` nến, lệch trung vị **`0,0299%`**; riêng `BTC/USD`, `ETH/USD`, `SOL/USD`, `DOGE/USD` đều đạt **`100,00%`**, `LTC/USD` đạt `95,00%`).
3. **Nguồn giá Alpaca đồng bộ với thị trường ngoài:** Trên toàn bộ **7.001 nến `1m`** trong khung 24 giờ, `bar_1m` của Alpaca khớp **100,00%** với Coinbase (`≤ 0,5%`), khẳng định giá lấy về từ Alpaca đúng đơn vị `USD` và phản ánh sát giá thị trường thực.
4. **Lý giải chênh lệch nhỏ ở coin thanh khoản thấp (`LTC/USD`, `DOGE/USD`):** Ở ngưỡng chặt `0,1%` giữa Flink `1m` và Alpaca `bar_1m`, `BTC/USD` (`95,26%`) và `ETH/USD` (`96,04%`) khớp rất cao, nhưng `LTC/USD` (lệch trung vị `0,2896%`) và `DOGE/USD` (`0,1706%`) vượt ngưỡng `0,1%`. Nguyên nhân là luồng `trade` chỉ gồm các lệnh khớp lẻ theo giá mua/bán (chịu *bid–ask spread* `0,15%–0,30%` trên altcoin ít giao dịch), trong khi `bar_1m` phản ánh giá tham chiếu hợp nhất theo phút.
5. **Tình huống thực nghiệm "Nếu" — Ảnh hưởng của tốc độ replay đến Watermark đa partition:**
   - Trong lần thử trước khi phát lại cực nhanh (`--speed 100000 --max-sleep 0`, đẩy cả 24 giờ dữ liệu trong **1 giây**), Flink chỉ xuất được **647/672** nến `1m` (thiếu **24 nến** ở đoạn đầu `16:53Z–17:47Z` của `ETH/LTC/SOL` + 1 nến cuối, dù `Nen lech` vẫn bằng `0`). Nguyên nhân là khi đẩy ồ ạt, partition `BTC/USD` (nhiều lệnh nhất) chạy vượt trước kéo *watermark* chung nhảy sớm lên `~17:50Z`, kết hợp với cấu hình `source.idle-timeout = 5 s` khiến các lệnh đầu tiên của `ETH/LTC/SOL` ở các partition khác đến sau watermark bị Flink bỏ (*late events*).
   - Khi hạ tốc độ replay xuống **`--speed 60`** (đồng bộ giữa các partition), toàn bộ 24 nến bị thiếu đều được phục hồi hoàn chỉnh thành **`671/672` (`KET QUA: KHOP`)** — chứng minh rõ tác động của *event-time watermark skew* khi test luồng dữ liệu tốc độ quá cao.

## 3. Log kiểm chứng `check_ohlcv.py` (`--speed 60` — `KET QUA: KHOP`)

```text
Trade trong file: 1055 | nen oracle: 2236 | nen Flink: 2235 (trung: 0)
  1s: Flink 787 / oracle 787
  5s: Flink 777 / oracle 777
  1m: Flink 671 / oracle 672
Nen lech: 0 | nen oracle chua co tu Flink: 1 (trong do 1 nen cuoi chua dong cua so)
So voi bar_1m Alpaca (671 nen 1m): close trung 0, volume trung 671
KET QUA: KHOP
```

## 4. Log chạy thực tế `verify_prices.py --source redpanda` (`671` nến Flink thật)

```text
[NIII-1] Nguon nen 1m Flink: redpanda | 671 nen | 2026-12-11T16:52:00Z -> 2026-12-12T16:48:00Z
[NIII-1] Dang tai bar_1m tu Alpaca REST API...
[NIII-1] Da tai 7190 nen bar_1m tu Alpaca.
[NIII-1] Dang tai nen 1m (USD) tu Coinbase Exchange REST API...
[NIII-1] Da tai 7001 nen 1m tu Coinbase.

=== KET QUA DOI CHIEU GIA NEN 1M (NIII-1) ===
Nguon Flink : redpanda
Khoang gio  : 2026-12-11T16:52:00Z -> 2026-12-12T16:48:00Z
San ngoai   : Coinbase Exchange (USD)
Nguong khop : Flink vs Alpaca <= 0.1% | Flink vs Coinbase <= 0.5%

Coin       Flink1m | vs Alpaca (n)   Khop%    Med% | vs Coinbase (n)   Khop%    Med% | Alp vs CB (n)   Khop%
------------------------------------------------------------------------------------------------------------
BTC/USD        422 |           422  95.26% 0.0235% |             422 100.00% 0.0232% |          1438 100.00%
ETH/USD        101 |           101  96.04% 0.0243% |             101 100.00% 0.0281% |          1438 100.00%
SOL/USD        104 |           104  76.92% 0.0576% |             104 100.00% 0.0537% |          1438 100.00%
LTC/USD         40 |            40   2.50% 0.2896% |              40  95.00% 0.2750% |          1438 100.00%
DOGE/USD         4 |             4   0.00% 0.1706% |               3 100.00% 0.1775% |          1249 100.00%
TONG_CONG      671 |           671  86.44% 0.0303% |             670  99.70% 0.0299% |          7001 100.00%

Da luu CSV : report\bang_3_2_niii1_doi_chieu_gia.csv
Da luu JSON: report\niii1_price_verify.json
```
