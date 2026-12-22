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

Điểm từng câu: `part2/evidence/NII1_cham_diem.csv`. Câu trả lời và nguồn: `part2/evidence/NII1_ket_qua_day_du.json`. Tám câu còn lại không đổi điểm.

| | Tắt NII-1 | Bật NII-1 |
|---|---|---|
| Q07 | ![](hinh_nii1_q07_truoc.png) | ![](hinh_nii1_q07_sau.png) |
| Q09 | ![](hinh_nii1_q09_truoc.png) | ![](hinh_nii1_q09_sau.png) |

## Hạn chế

- Q02, Q05, Q08 vẫn chưa đúng vì đoạn tìm được thiếu thông tin cần thiết.
- Q09 chưa nêu tên AWS và Google.
- Điểm do Claude chấm theo đáp án II06 và cách chấm II07, nhóm cần duyệt lại. Số đo lấy trước khi ghép bộ lọc NII-4.
- Câu chữ có thể khác nhau giữa các lần chạy, nên ảnh không trùng từng chữ với file kết quả.
