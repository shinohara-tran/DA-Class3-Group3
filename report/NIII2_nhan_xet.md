# NIII-2: Độ trễ khi hệ thống chạy thật có vượt ngưỡng không? (mục 3.3)

**Trước khi sửa: có. Sau khi sửa: không.** Với ngưỡng 5 giây, khi chạy live, nến 1s từng trễ p50 46,40 giây. Sau khi producer gửi thêm nhịp thời gian mỗi giây, p50 còn 2,78 giây, p95 3,26 giây và không nến nào vượt ngưỡng.

Độ trễ của một nến = lúc nến đến topic `crypto.ohlcv` (giờ Kafka) trừ lúc kết thúc cửa sổ nến, cùng cách tính với III10. Gộp 5 coin. Số liệu: `bang_3_8_niii2_do_tre.csv`.

| Lần chạy | Khung | Số nến | p50 (s) | p95 (s) | Trễ nhất (s) | Nến trễ hơn 5 s |
|---|---|--:|--:|--:|--:|--:|
| **Live, trước** (22/12, khoảng 1 giờ, 74 lệnh) | 1s | 46 | 46,40 | 101,13 | 222,81 | 46/46 |
| | 5s | 45 | 44,47 | 120,81 | 220,81 | 45/45 |
| | 1m | 38 | 53,38 | 120,99 | 180,90 | 38/38 |
| **Live, có nhịp** (23/12, 65 phút, 56 lệnh) | 1s | 45 | 2,78 | 3,26 | 3,29 | 0/45 |
| | 5s | 44 | 2,78 | 3,24 | 3,28 | 0/44 |
| | 1m | 37 | 2,72 | 3,28 | 3,29 | 0/37 |
| **Replay x10, trước** (149 lệnh) | 1s | 95 | 10,04 | 28,31 | 53,14 | 92/95 |
| | 5s | 79 | 8,33 | 26,29 | 47,89 | 70/79 |
| | 1m | 27 | 8,33 | 32,88 | 32,88 | 27/27 |
| **Replay x10, có nhịp** (444 lệnh) | 1s | 307 | 2,78 | 3,22 | 3,36 | 0/307 |
| | 5s | 262 | 2,76 | 3,20 | 3,31 | 0/262 |
| | 1m | 96 | 2,80 | 3,24 | 3,25 | 0/96 |

## Vì sao trễ và sửa thế nào

Flink chỉ chốt nến khi có bản tin mới hơn cuối nến ít nhất 2 giây (watermark). Lệnh Alpaca thưa: khi đo ngày 22/12, hai lệnh liên tiếp cách nhau 27,2 giây (trung vị), p95 là 231,4 giây. Vì vậy nến phải nằm chờ lệnh kế tiếp.

Producer nay gửi mỗi giây một bản tin `heartbeat` cho từng coin vào `crypto.trades`. Bản tin này chỉ mang giờ, không có giá. Job OHLCV chỉ gom `trade`, nên nhịp không tạo nến và không đổi giá hay khối lượng. Độ trễ còn lại gồm 2 giây chờ lệnh đến muộn, tối đa khoảng 1 giây chờ nhịp kế tiếp, và thời gian xử lý.

## Chốt sớm hơn có làm mất lệnh không?

**Chưa thấy mất lệnh nào.** So từng giây giữa `crypto.trades` và số lệnh trong nến 1s: live bỏ 0/56 lệnh, replay x10 bỏ 0/444 lệnh.

Rủi ro vẫn còn. Lệnh live tới máy trễ nhất 1,89 giây, sát mức 2 giây của watermark. Khi mạng chậm hơn, lệnh đến muộn có thể bị bỏ khỏi nến. Replay không kiểm được rủi ro này, vì lệnh được đóng giờ ngay lúc gửi.

## Cách dùng

- Nhịp tự bật khi chạy `part3/producer.py`. Tắt bằng `--no-heartbeat` để đo lại trạng thái trước khi sửa.
- Đo replay: `python part3/replay.py --speed 10 --stamp-now --max-sleep 600`. Với `--shift-time` ở x10, giờ sự kiện chạy nhanh hơn đồng hồ nên hiệu số không phải độ trễ.
- Ghi bảng và đếm lệnh bị bỏ: `python part3/latency_report.py --label "..." --since <UTC>`.
- Dashboard hiện p50, p95 và báo đỏ khi p95 vượt ngưỡng (chỉnh ở thanh bên, mặc định 5 giây).

## Giới hạn

- Live có nhịp chỉ đo một đợt 65 phút buổi chiều với 56 lệnh, nên p95 dựa trên ít nến.
- Trước và sau không đo cùng lúc: lượng lệnh khác nhau, và đợt replay trước ngắn hơn.
- Live trước khi sửa gồm hai đợt cách nhau khoảng 1 phút. Nến trễ nhất (222,81 giây) nằm ở chỗ nghỉ này, không nên dùng làm số đại diện.
- Nếu producer dừng, nhịp cũng dừng, nên nến cuối chưa chốt cho tới khi chạy lại. Báo mất kết nối thuộc NIII-3.

Ảnh chụp ngày 23/12, trên Redpanda sạch chỉ có dữ liệu của chính lần đo: `hinh_3_7_niii2_replay_x10.png`, `hinh_3_8_niii2_live.png`. Dashboard lấy tối đa 50 nến trong 1 giờ gần nhất, nên số nến trên ảnh ít hơn trong bảng.
