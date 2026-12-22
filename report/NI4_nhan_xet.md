# NI-4: Nếu nhập rác hoặc gõ sai tên thì sao?

Người làm: Trần Hoàng. Code: `part1/app.py` (`validate_name`, tab NI-4). Test: `pytest -q part1/test_app.py`.

## Cách xử lý

| Đầu vào | App làm gì |
|---|---|
| Ô trống, chỉ khoảng trắng | Chặn: "Chưa nhập tên" |
| Chỉ có số, ký hiệu hoặc emoji | Chặn: "Tên phải có chữ cái" |
| Dài quá 60 ký tự | Chặn: có thể đã dán nhầm một đoạn văn |
| Tên kèm emoji hoặc chữ số | Bỏ phần thừa, cảnh báo, vẫn embed |
| Cosine cao nhất dưới 0,65 | Vẫn hiện kết quả, cảnh báo "Không đủ giống ai trong nhóm" |

## Kết quả

![Bảng nhập rác và gõ sai](hinh_ni4_bang_nhap_rac_go_sai.png)

1. 8/8 đầu vào rác được xử lý như thiết kế; 8/8 tên gõ sai vẫn khớp đúng người (`bang_ni4_go_sai.csv`).
2. Sai dấu thanh hoặc sai vị trí dấu không ảnh hưởng (cosine bằng 1), vì mô hình tự bỏ dấu trước khi embed.
3. Sai chữ cái ảnh hưởng nhiều hơn. Thấp nhất là `Đinh Thanh Tùg`: 0,7037, chỉ hơn người thứ hai 0,1286.
4. Ngưỡng 0,65 nằm giữa người lạ giống nhất (0,625, Đặng Quốc Khánh với Đinh Thanh Tùng) và tên gõ sai thấp nhất (0,704).
5. Cosine cao không chứng minh là cùng một người: Trần Minh Hoàng và Nguyễn Đức Huy Hoàng đã đạt 0,72. Ngưỡng chỉ dùng để nhận ra người lạ.

Người lạ `Đặng Quốc Khánh`: gần nhất là Đinh Thanh Tùng (0,6246), app cảnh báo không đủ giống ai trong nhóm.

![Người lạ có cảnh báo](hinh_ni4_nguoi_la_sau.png)

Trước khi có ngưỡng 0,65, app chỉ báo thành viên gần nhất mà không cảnh báo, kể cả khi cosine chỉ 0,4096 ([ảnh trước khi sửa](hinh_ni4_nguoi_la_truoc.png), chụp với đầu vào khác).

Ảnh khác: [chặn chuỗi toàn số](hinh_ni4_chan_toan_so.png), [bỏ emoji](hinh_ni4_bo_emoji.png), [gõ sai 1 chữ](hinh_ni4_go_sai_1_chu.png).

## Hạn chế

Ngưỡng chọn trên 3 tên lạ và 8 tên gõ sai nên chỉ là ngưỡng thử nghiệm. Tên viết tắt như `T. M. Hoàng` (0,62) cũng bị cảnh báo.
