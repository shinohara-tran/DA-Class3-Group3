# NIII-2: Độ trễ khi hệ thống chạy thật có vượt ngưỡng không? (mục 3.3)

**Có.** Với ngưỡng 5 giây, cả live lẫn replay x10 đều vượt. Dashboard hiện p50, p95 và báo đỏ khi p95 vượt ngưỡng.

Độ trễ của một nến = lúc nến đến topic `crypto.ohlcv` (giờ Kafka) trừ lúc kết thúc cửa sổ nến, cùng cách tính với III10. Đo ngày 22/12/2026, gộp 5 coin. Số liệu: `bang_3_8_niii2_do_tre.csv`.

| Lần chạy | Khung | Số nến | p50 (s) | p95 (s) | Trễ nhất (s) | Nến trễ hơn 5 s |
|---|---|--:|--:|--:|--:|--:|
| Replay x10 (10 phút, 149 lệnh) | 1s | 95 | 10,04 | 28,31 | 53,14 | 92/95 |
| | 5s | 79 | 8,33 | 26,29 | 47,89 | 70/79 |
| | 1m | 27 | 8,33 | 32,88 | 32,88 | 27/27 |
| Live Alpaca (khoảng 1 giờ, 74 lệnh) | 1s | 46 | 46,40 | 101,13 | 222,81 | 46/46 |
| | 5s | 45 | 44,47 | 120,81 | 220,81 | 45/45 |
| | 1m | 38 | 53,38 | 120,99 | 180,90 | 38/38 |

## Vì sao trễ

Chủ yếu do lệnh thưa. Flink chỉ chốt nến khi có bản tin mới hơn cuối nến ít nhất 2 giây (watermark). Khi live, hai lệnh liên tiếp cách nhau 27,2 giây (trung vị), p95 là 231,4 giây. Tính từ lúc bản tin kích chốt đó tới nơi, nến 1s live chỉ mất p50 0,28 giây và p95 1,21 giây để ra topic. III10 với 100 đến 3.000 lệnh/giây cũng chỉ trễ khoảng 2,3 giây.

Ở replay x10, khoảng này là p50 3,56 giây và p95 13,08 giây. Nguyên nhân có thể là job chờ coin khác tới 5 giây (`idle-timeout`) trước khi bỏ qua; phần này chưa kiểm chứng riêng.

## Cách dùng

- Dashboard: chọn khung nến; ngưỡng chỉnh ở thanh bên, mặc định 5 giây. Số đo lấy tối đa 50 nến mới nhất, trong vòng 1 giờ tính từ nến cuối.
- Đo replay phải dùng `python part3/replay.py --speed 10 --stamp-now --max-sleep 600`. Với `--shift-time` ở x10, giờ sự kiện chạy nhanh hơn đồng hồ nên hiệu số không phải độ trễ; dashboard báo không tính được.
- Ghi bảng: `python part3/latency_report.py --label "..." --since <UTC>`.

## Giới hạn

- Live chỉ có 74 lệnh trong khoảng 1 giờ buổi tối, nên p95 dựa trên ít nến.
- Live gồm hai đợt 31 phút, giữa hai đợt producer nghỉ khoảng 1 phút. Nến trễ nhất (222,81 giây, kết thúc lúc 22:10:18) nằm ngay chỗ nghỉ này, nên không dùng làm số đại diện.
- Số đo chỉ cập nhật khi có nến ra. Nếu luồng dừng hẳn, số cũ vẫn đứng yên kèm giờ của nến cuối; báo mất kết nối thuộc NIII-3.
- Chưa giảm độ trễ. Bỏ chờ watermark hoặc hiện nến tạm thời sẽ nhanh hơn, đổi lại nến có thể thay đổi sau khi hiện.

Ảnh: `hinh_3_7_niii2_replay_x10.png`, `hinh_3_8_niii2_live.png`.
