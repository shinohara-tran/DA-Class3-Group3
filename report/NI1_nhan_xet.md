# NI-1 — Xử lý tên bỏ dấu, đảo thứ tự họ tên và viết tắt (Mục 1.6)

Bảng số liệu xuất từ `part1/app.py` (`report/bang_1_7_ni1_chuan_hoa_ten.csv`), chạy trên mô hình local `Xenova/all-MiniLM-L6-v2` (`onnx/model_quantized.onnx`, sau PR #51).

| Loại biến thể | Tên nhập vào | Tên gốc | Trước chuẩn hóa | Sau bỏ dấu (`Đ→D`) | Sau bỏ dấu + sắp từ | Chênh lệch (`Δ`) |
| :--- | :--- | :--- | --: | --: | --: | --: |
| Bỏ dấu | `Tran Minh Hoang` | Trần Minh Hoàng | 1,0000 | 1,0000 | 1,0000 | +0,0000 |
| Bỏ dấu (có Đ) | `Dinh Thanh Tung` | Đinh Thanh Tùng | 0,8200 | **1,0000** | **1,0000** | **+0,1800** |
| Bỏ dấu (có Đ) | `Nguyen Duc Huy Hoang` | Nguyễn Đức Huy Hoàng | 0,8921 | **1,0000** | **1,0000** | **+0,1079** |
| Bỏ dấu | `Nguyen Tien Binh` | Nguyễn Tiến Bình | 1,0000 | 1,0000 | 1,0000 | +0,0000 |
| Đảo thứ tự | `Hoàng Trần Minh` | Trần Minh Hoàng | 0,9741 | 0,9741 | **1,0000** | **+0,0259** |
| Đảo thứ tự | `Bình Nguyễn Tiến` | Nguyễn Tiến Bình | 0,9618 | 0,9618 | **1,0000** | **+0,0382** |
| Viết tắt | `T. M. Hoàng` | Trần Minh Hoàng | 0,6212 | 0,6560 | 0,6836 | +0,0624 |
| Viết tắt | `N. T. Bình` | Nguyễn Tiến Bình | 0,5231 | 0,5322 | 0,5018 | -0,0214 |

## Nhận xét (dùng cho mục 1.6 và slide)

1. Với tên bỏ dấu **không chứa chữ `Đ`** (`Tran Minh Hoang`, `Nguyen Tien Binh`), tokenizer của `all-MiniLM-L6-v2` đã tự bỏ dấu thanh nên cosine trước và sau chuẩn hóa đều đạt `1,0000`.
2. Với tên **chứa chữ `Đ`** (`Dinh Thanh Tung`, `Nguyen Duc Huy Hoang`), tokenizer không tự chuyển `Đ → D` khiến cosine ban đầu tụt xuống `0,8200–0,8921`; sau khi bật chuẩn hóa bỏ dấu + `Đ → D` cả hai phía, cosine phục hồi lên **`1,0000`** (`+0,1079` đến `+0,1800`).
3. Với tên **đảo thứ tự họ tên** (`Hoàng Trần Minh`, `Bình Nguyễn Tiến`), cosine gốc vốn đã khá cao (`0,9618–0,9741`) nhưng vẫn chưa đồng nhất; khi bật thêm chuẩn hóa sắp xếp từ (`sort_tokens`), cả hai phía trùng khít hoàn toàn và đạt **`1,0000`**.
4. Với tên **viết tắt** (`T. M. Hoàng`, `N. T. Bình`), việc bỏ dấu chấm giúp tăng nhẹ cosine (`0,6212 → 0,6560` và `0,5231 → 0,5322`) nhưng điểm vẫn dừng ở mức trung bình (`0,50–0,68`) do đã mất thông tin âm tiết của họ/đệm — trong ứng dụng tài chính (KYC/AML), cần kết hợp thêm luật đối chiếu chữ cái đầu thay vì chỉ dựa vào ngưỡng cosine embedding.
