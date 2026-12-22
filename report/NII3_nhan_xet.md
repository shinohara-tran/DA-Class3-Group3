# NII-3: Số và năm viết lộn xộn trong câu hỏi (mục 2.2, 2.3)

Đo ngày 22/12/2026 bằng `python part2/eval_nii3.py`: 14.022 đoạn (`team_docs_final`), `sparse_dense`, 3 đoạn mỗi câu, `qwen2.5:3b`. "Trước" là app có NII-1, tắt nút NII-3. Bảng đầy đủ: `part2/evidence/NII3_truoc_sau.csv`.

| Câu hỏi | Đoạn đúng năm, trước | Đoạn đúng năm, sau | Trả lời trước | Trả lời sau |
|---|:-:|:-:|---|---|
| What were Apple total net sales in FY23? | 1/3 | 3/3 | 383,285 (thiếu đơn vị) | $383,285 million |
| Doanh thu thuần của Apple năm tài chính 2023 có phải 383,3 tỷ USD không? | 2/3 | 3/3 | Báo chưa đủ bằng chứng | $383,285 million, khớp |
| What was Microsoft's total revenue in FY'24? | 0/3 | 3/3 | 32,000 (**sai**) | 245,122 (đúng, thiếu đơn vị) |
| Was Tesla total revenue $81.46B in 2022? | 3/3 | 3/3 | $81.46 billion (lặp lại số trong câu hỏi, đoạn nguồn không có số này) | $81,462 million, khớp |
| Doanh thu của Tesla năm 2022 có phải 96,8 tỷ USD không? (số cố ý sai) | 2/3 | 3/3 | Lỗi định dạng, không hiển thị | $81,462 million, KHÔNG khớp |
| NVIDIA total revenue fiscal 2023 | 1/3 | 3/3 | 26,974 | $26,974 triệu, kèm số hai năm trước |
| Compare AMD total net revenue in 2022 and 2023 | 3/3 | 4/4 | Đúng cả hai năm | Đúng cả hai năm |
| What were Apple total net sales in FY19? (kho không có) | 0/3 | không lấy đoạn nào | Báo chưa đủ bằng chứng | Báo kho không có FY2019, đang có FY2023 đến FY2025 |

Bảy câu có dữ liệu trong kho: đoạn đúng năm tăng từ 12/21 lên 22/22, câu trả lời đúng số tăng từ 4/7 lên 7/7.

## Cách làm

1. Đưa `$383.3B`, `383,3 tỷ USD`, `383.3 billion dollars` về một cách viết; `FY23`, `FY'23`, `năm tài chính 2023` về một năm bốn chữ số.
2. Câu có năm chỉ lấy đoạn thuộc báo cáo năm đó (10-K, 20-F). Câu có nhiều năm thì chia đều số đoạn cho từng năm.
3. Câu nói rõ năm tài chính mà kho không có thì báo thiếu và liệt kê các năm đang có, không lấy năm khác thay.
4. Câu dạng "có phải X tỷ không": mô hình chỉ đọc số trong báo cáo, chương trình tự so sánh. Khi để mô hình tự so, nó từng kết luận 383.285 triệu không khớp 383,3 tỷ.

## Giới hạn

- Bộ thử có 8 câu, do người làm chức năng này tự chọn, và quy tắc được chỉnh trên một phần các câu đó. Con số trên chưa phải độ chính xác chung của app.
- Câu hỏi theo quý ("quý 3/2025", "Q3 2025") chưa lọc theo kỳ, vì kho ghi tháng nộp báo cáo chứ không ghi quý tài chính.
- "Năm 2023" không nói rõ được hiểu là năm tài chính 2023. Với NVIDIA, năm tài chính 2023 kết thúc tháng 1/2023.
- Lọc đúng năm không sửa được lỗi đọc bảng: câu Q02 của II06 vẫn trả lời nhóm lớn nhất của Apple là Services, đáp án đúng là iPhone.
- 9/10 câu của II06 không có năm hay số tiền nên không bị thay đổi.

Ảnh: `hinh_2_nii3_truoc.png` (tắt), `hinh_2_nii3_sau.png` (bật), `hinh_2_nii3_thieu_nam.png` (hỏi năm không có trong kho).
