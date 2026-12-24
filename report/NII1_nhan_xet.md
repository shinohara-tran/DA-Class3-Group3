# NII-1: Nếu hỏi bằng tiếng Việt hoặc so sánh 2 công ty thì sao?

Người làm: Trần Hoàng. Code: `part2/rag.py`, `part2/app.py`. Test: `pytest -q part2/test_rag.py`. Đo lại: `python part2/eval_nii1.py`.

## Cách xử lý

- Câu có chữ ngoài bảng ASCII được dịch sang tiếng Anh trước khi tìm; câu trả lời viết bằng tiếng Anh rồi dịch lại, app giữ bản gốc để đối chiếu.
- Nhận ra 13 công ty trong câu hỏi và chỉ tìm trong báo cáo của công ty đó.
- Câu so sánh: tìm và hỏi mô hình riêng cho từng công ty, để không lấy ý của công ty này gán cho công ty kia.

## Kết quả trên 10 câu II06 (k = 3, sparse_dense, qwen2.5:3b)

| | Trước | Sau |
|---|---|---|
| Điểm (thang 0–2 mỗi câu) | 7/20 | 10/20 |
| Trích nguồn đúng | 4/9 | 6/9 |
| Q07 so sánh Eli Lilly và JPMorgan | 0 | 2 |
| Q09 hỏi bằng tiếng Việt | 0 | 1 |

Câu trả lời và nguồn: `part2/evidence/NII1_ket_qua_day_du.json`. Tám câu còn lại không đổi điểm.

## Đo lại bản nộp (24/12/2026, k = 4, đủ mọi cải tiến)

| | Trước | Sau NII-1 | Bản nộp |
|---|---|---|---|
| Điểm | 7/20 | 10/20 | 15/20 |
| Trích nguồn đúng | 4/9 | 6/9 | 9/9 |

Lần chạy ngày 24/12 (`part2/evidence/U06_lan_chay_24_12.json`) được 14/20 và 8/9. Riêng Q02, mô hình đọc đủ bảng doanh thu của Apple mà vẫn chọn Services là nhóm lớn nhất. Sau đó phép so sánh được giao cho chương trình (`largest_part` trong `part2/rag.py`), thử lại trên đúng các đoạn của lần chạy đó thì ra iPhone, nên Q02 tính 2 điểm. Các câu khác giữ điểm của lần chạy.

Điểm và nhận xét từng câu: `part2/evidence/NII1_cham_diem.csv`. Câu phải nhờ mô hình viết mất 7,5 đến 23,4 giây; câu tra bảng số liệu gần như tức thì.

| | Tắt NII-1 | Bật NII-1 |
|---|---|---|
| Q07 | ![](hinh_nii1_q07_truoc.png) | ![](hinh_nii1_q07_sau.png) |
| Q09 | ![](hinh_nii1_q09_truoc.png) | ![](hinh_nii1_q09_sau.png) |

## Hạn chế

- Năm câu còn 1/2 điểm vì thiếu ý (Q01, Q04, Q06, Q08, Q09). Q04 còn ghi nhầm chức danh của Elon Musk. Ở Q06 và Q08, đoạn tìm được có ý cần nêu nhưng mô hình bỏ qua.
- Q09 chưa nêu tên AWS và Google.
- Điểm do Claude chấm theo đáp án II06 và cách chấm II07, Tùng đã duyệt ngày 24/12/2026.
- Câu chữ có thể khác nhau giữa các lần chạy, nên ảnh không trùng từng chữ với file kết quả.


## Kiểm tra Q02 trên ứng dụng sau sửa

Tùng chạy lại đúng câu Q02 trên ứng dụng và cung cấp ảnh bên dưới. Ứng dụng trả tổng doanh thu FY2023 là 383.285 triệu USD, iPhone đóng góp lớn nhất với 200.583 triệu USD (52,3%), Services đứng thứ hai với 85.200 triệu USD (22,2%). Nguồn S2 hiển thị Apple 10-K FY2023 cùng các dòng iPhone, Services và Total net sales. Giao diện ghi tìm 1,8 giây và viết câu trả lời 0,0 giây.

Kết quả này xác nhận Q02 đạt 2/2 sau sửa. Tổng 15/20 là kết quả của chín câu trong lần chạy đầy đủ cộng Q02 kiểm tra lại sau sửa. File U06_lan_chay_24_12.json vẫn giữ nguyên để bảo toàn bản ghi trước sửa. Mục Cài đặt đóng trong ảnh nên ảnh không xác nhận riêng giá trị k và phương thức tìm kiếm.

Bản ghi các giá trị đọc từ ảnh nằm ở [Q02_sau_sua_24_12_anh.json](../part2/evidence/Q02_sau_sua_24_12_anh.json). File này được chép từ minh chứng người dùng gửi, không phải JSON thô do backend xuất.

![Q02 sau sửa trên ứng dụng](hinh_q02_sau_sua_24_12.png)
