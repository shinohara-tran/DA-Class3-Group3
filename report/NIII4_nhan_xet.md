# NIII-4: Nếu tin mơ hồ, không phải tiếng Anh hoặc bị trùng thì sao?

Người làm: Trần Hoàng. Code: `part3/news_producer.py`, `part3/dashboard.py`, `part3/dashboard_data.py`. Test: `pytest -q part3`.

## Cách xử lý

- "DOGE" viết hoa chỉ tính là coin khi tiêu đề có ngữ cảnh crypto và không có ngữ cảnh chính phủ. Tin mơ hồ thì bỏ.
- Bỏ tiêu đề không phải tiếng Anh, vì FinBERT chỉ học tiếng Anh.
- Bỏ tin trùng tiêu đề trong 24 giờ.
- Dashboard giữ tối đa 1.440 nến 1 phút (trước là 300) và mở khung nhìn tới tin sớm nhất.

## Kết quả

| Phép thử | Luật cũ | Luật mới |
|---|---|---|
| 18 tiêu đề có nhãn (`data/labels/news_filter_cases.csv`) | 11/18 | 18/18 |

![Bộ lọc trên 18 tiêu đề](hinh_niii4_bo_loc_18_tieu_de.png)

Trên 711 tin crypto thật đã lưu: 0 tin có chữ ngoài ASCII, 1 tin trùng, 0 tin chỉ viết "DOGE". Quét lại 328.504 tin từ 29/04 đến 22/12/2026, luật DOGE mới không bắt thêm tin nào trong các tháng 4–11.

![711 tin thật](hinh_niii4_711_tin_that.png)

Dashboard phát lại dữ liệu BTC/USD ngày 11–12/12/2026: 422 nến, 2 điểm FinBERT (−0,58 và −0,12).

![Overlay](hinh_niii4_overlay.png)
![Tin và cảnh báo](hinh_niii4_tin_va_canh_bao.png)

## Hạn chế

- 18 tiêu đề do nhóm tự viết nên chỉ chứng minh luật chạy đúng ý. Trên tin thật, bộ lọc chủ yếu có tác dụng phòng ngừa.
- 711 tin là tin đã qua lọc, nên không cho biết Alpaca có bao nhiêu tin về cơ quan DOGE.
- Ảnh dashboard là dữ liệu phát lại, không phải chạy trực tiếp. Đường tím chỉ nối các tin theo giờ đăng, không cho thấy tin làm giá thay đổi.
