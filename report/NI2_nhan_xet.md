# NI-2 — Tên nước ngoài và lựa chọn mô hình (Mục 1.1 / 1.6)

Số liệu từ tab NI-2 của `part1/app.py` (`report/bang_1_8_ni2_ten_nuoc_ngoai.csv`). Hai mô hình đều chạy local, bản ONNX lượng tử hóa:
`all-MiniLM-L6-v2` (L6) và `paraphrase-multilingual-MiniLM-L12-v2` (đa ngữ).

**Cách đo.** Mỗi tên nhập có đúng một "tên đúng" (cùng tên, viết cách khác) trong danh sách 22 tên gồm 9 tên đúng, 6 tên gây nhiễu
(ví dụ Wang Fang cạnh Wang Wei) và 7 tên của nhóm. Mô hình xếp hợp lý khi tên đúng đứng hạng 1.

| Nhóm tên | L6 đúng hạng 1 | Đa ngữ đúng hạng 1 |
| :--- | --: | --: |
| Khác hệ chữ (Trung, Nhật, Hàn, Nga, Ả Rập, Hindi) | 1/6 | **4/6** |
| Chữ Latin (gõ khác, đảo họ tên, dấu Tây Âu) | 5/5 | 5/5 |

## Nhận xét (dùng cho báo cáo và slide)

1. Với tên **khác hệ chữ**, mô hình đa ngữ hợp lý hơn: `Иван Петров`, `محمد علي`, `राहुल शर्मा`, `田中宏` đều khớp đúng bản Latin với cosine 0,91–0,96. L6 chỉ đúng `محمد علي`, với cosine thấp (0,41).
2. Một nguyên nhân là từ vựng: L6 không có chữ `伟` và `宏`, các chữ này thành `[UNK]` và mất nghĩa. App cảnh báo khi gặp trường hợp này và gợi ý đổi mô hình.
3. Mô hình đa ngữ **vẫn sai 2/6**: `王伟` bị xếp gần Wang Fang (0,885) hơn Wang Wei (0,835); `김민준` gần Đặng Quốc Khánh nhất, Kim Min-jun chỉ đứng hạng 7.
4. Với tên **chữ Latin**, hai mô hình ngang nhau (5/5), nên không cần đổi mô hình.
5. Đổi sang đa ngữ có cái giá: cosine giữa các tên khác nhau cũng cao. Người lạ Đặng Quốc Khánh đạt 0,894 với một thành viên, cao hơn tên gõ sai `Trần Minh Hoàg` so với tên đúng (0,754). Vì vậy không đặt được ngưỡng nhận người lạ như L6 (0,65); mô hình đa ngữ chỉ nên dùng để xếp hạng.

**Hạn chế:** chỉ 11 tên thử do nhóm tự chọn, mỗi hệ chữ một tên, nên kết quả cho thấy xu hướng chứ không phải độ chính xác chung.
