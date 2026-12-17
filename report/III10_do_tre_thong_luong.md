# III10 — Độ trễ đầu-cuối và thông lượng của luồng Flink

Số liệu thô: `bang_3_3_do_tre_thong_luong.csv`. Đo lại: chạy Redpanda, cụm Flink, `flink_ohlcv.py`, `flink_alerts.py`, rồi
`python part3/flink/measure_latency.py`.

**Cách đo.** Script tự phát trade giả lập (giá đi ngẫu nhiên, 5 coin, `timestamp` = lúc gửi) vào `crypto.trades` ở 4 mức
tốc độ, mỗi mức 40 giây, giữa mỗi mức chèn một cú tăng giá 2% để job III09 phát cảnh báo. Độ trễ của một nến là thời điểm
nến đến topic `crypto.ohlcv` (timestamp Kafka) trừ thời điểm kết thúc cửa sổ của nến; độ trễ cảnh báo tính tương tự trên
`crypto.alerts`. Thông lượng tối đa: bắn liền 200.000 trade nhanh nhất có thể, đo thời gian đến khi nến 1s cuối cùng của
loạt này ra khỏi Flink.

**Môi trường.** Laptop Intel Core i5-12450HX (12 luồng), RAM 16 GB, Docker Desktop trên WSL2; Redpanda 1 node; Flink 1.20.1
gồm 1 JobManager và 1 TaskManager 4 slot, độ song song 1; hai job chạy đồng thời.

## Bảng 3.x. Độ trễ đầu-cuối theo tốc độ đầu vào

| Tốc độ gửi (trade/s) | Trade Flink đếm được/s | Nến 1s p50 / p95 (s) | Nến 5s p50 / p95 (s) | Cảnh báo p50 / p95 (s) |
|---|---|---|---|---|
| 10 | 10 | 2,92 / 3,89 | 2,67 / 3,07 | 2,89 / 3,18 |
| 100 | 100 | 2,32 / 2,35 | 2,42 / 2,44 | 2,43 / 2,46 |
| 1.000 | 1.000 | 2,20 / 2,23 | 2,29 / 2,32 | 2,31 / 2,42 |
| 3.000 | 3.000 | 2,27 / 2,30 | 2,25 / 2,28 | 2,37 / 2,44 |

**Thông lượng tối đa:** 200.000 trade gửi trong 6,9 giây (28.824 trade/s, giới hạn bởi script Python gửi tin); Flink gom
xong toàn bộ sau 10,7 giây, tức khoảng **18.700 trade/giây**. Nến cuối cùng ra 3,74 giây sau trade cuối cùng.

## Nhận xét

1. Khoảng 2 giây trong độ trễ là chủ ý: job III08 đặt watermark trễ 2 giây để chờ tin đến muộn, nên nến chỉ được chốt khi
   có trade mới hơn cuối cửa sổ ít nhất 2 giây. Phần xử lý thực của Flink và Redpanda chỉ khoảng 0,2–0,4 giây.
2. Ở 10 trade/s độ trễ cao và dao động hơn (p95 3,89 giây) vì mỗi coin chỉ có khoảng 2 trade/giây: watermark chỉ tiến khi có
   trade mới, nên phải chờ thêm. Dữ liệu thật của Alpaca còn thưa hơn (6 giờ chỉ có 444 trade), khi đó độ trễ phụ thuộc
   chủ yếu vào khoảng cách giữa các lệnh; job dùng `idle-timeout` 5 giây để coin im lặng không giữ watermark.
3. Từ 100 đến 3.000 trade/s độ trễ gần như không đổi và Flink đếm đủ mọi trade, nghĩa là hệ thống chưa bị nghẽn. Mức này
   cao hơn nhiều so với luồng crypto thực tế của 5 coin.
4. Cảnh báo (III09) chậm hơn nến tương ứng khoảng 0,1 giây vì phải đi qua thêm một topic và một job.
5. Chưa đo nến 1m (mỗi mức chỉ 40 giây, không chứa trọn cửa sổ 1 phút); về nguyên lý độ trễ của nến 1m cũng bằng 2 giây
   watermark cộng thời gian xử lý.
