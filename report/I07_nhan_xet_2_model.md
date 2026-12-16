# I07 — So sánh all-MiniLM-L6-v2 và paraphrase-multilingual-MiniLM-L12-v2 trên 7 tên

Tạo lại bằng `python part1/compare_models.py`. Hai model chạy bằng sentence-transformers trên máy, nên số liệu
all-MiniLM-L6-v2 lệch nhẹ so với bảng I04 (vector taubyte chạy bản nén trong trình duyệt, cosine giữa hai cách tính 0,988–0,992).

Bảng và hình: `bang_1_3_cosine_2_model.csv`, `bang_1_4_ten_gan_nhat_2_model.csv`, `bang_1_5_co_dau_khong_dau.csv`, `hinh_1_8_heatmap_2_model.png`.

## Số liệu chính

| Chỉ số (21 cặp tên) | all-MiniLM-L6-v2 | multilingual-L12 |
|---|---|---|
| Cosine trung bình | 0,464 | 0,663 |
| Cosine nhỏ nhất / lớn nhất | 0,283 / 0,748 | 0,288 / 0,919 |

Tương quan hạng Spearman giữa hai model trên 21 cặp: 0,87.

| Thành viên | Gần nhất (all-MiniLM-L6-v2) | Gần nhất (multilingual-L12) |
|---|---|---|
| Trần Minh Hoàng | Nguyễn Đức Huy Hoàng (0,748) | Nguyễn Đức Huy Hoàng (0,919) |
| Nguyễn Tiến Bình | Nguyễn Đức Huy Hoàng (0,611) | Đinh Thanh Tùng (0,801) |
| Nguyễn Đức Huy Hoàng | Trần Minh Hoàng (0,748) | Trần Minh Hoàng (0,919) |
| Đinh Thanh Tùng | Đặng Quốc Khánh (0,643) | Nguyễn Đức Huy Hoàng (0,915) |

| Tên có dấu / không dấu | all-MiniLM-L6-v2 | multilingual-L12 |
|---|---|---|
| Trần Minh Hoàng / Tran Minh Hoang | 1,000 | 0,767 |
| Nguyễn Tiến Bình / Nguyen Tien Binh | 1,000 | 0,928 |
| Nguyễn Đức Huy Hoàng / Nguyen Duc Huy Hoang | 0,890 | 0,867 |
| Đinh Thanh Tùng / Dinh Thanh Tung | 0,819 | 0,863 |
| Đặng Quốc Khánh / Dang Quoc Khanh | 0,744 | 0,778 |
| Lê Thị Mai Anh / Le Thi Mai Anh | 1,000 | 0,943 |
| Dương Hải Yến / Duong Hai Yen | 1,000 | 0,320 |

## Nhận xét

1. **Model đa ngôn ngữ cho điểm cao hơn hẳn nhưng kém phân biệt hơn.** Cosine trung bình tăng từ 0,46 lên 0,66; bốn tên
   nam có họ phổ biến (Trần, Nguyễn, Đinh, Đặng) dồn vào khoảng 0,8–0,92. Model nhận ra tất cả đều là "tên người Việt" và đặt chúng
   gần nhau, nên khoảng cách giữa các tên ít mang thông tin riêng hơn.
2. **Thứ tự cặp gần/xa phần lớn giữ nguyên** (Spearman 0,87): cặp Trần Minh Hoàng – Nguyễn Đức Huy Hoàng (chung "Hoàng") gần nhất ở
   cả hai model; hai tên nữ Lê Thị Mai Anh, Dương Hải Yến vẫn xa nhóm. Tên gần nhất của Bình và Tùng thì đổi.
3. **all-MiniLM-L6-v2 bỏ dấu tiếng Việt.** Tokenizer của model (BERT uncased) chuyển "Trần Minh Hoàng" thành `tran minh ho ##ang`, nên
   tên có dấu và không dấu cho vector giống hệt (cosine 1,000). Chỉ chữ "Đ" không bị bỏ (không phải dấu kết hợp), vì vậy các tên có
   Đ lệch 0,74–0,89. Model thực chất so tên theo cách viết không dấu và cắt thành mảnh tiếng Anh (`ho ##ang`, `duo ##ng`).
4. **Model đa ngôn ngữ giữ nguyên chữ có dấu** (`▁Trần ▁Minh ▁Hoàng`), nên phân biệt được tên có dấu và không dấu. Hệ quả là
   kết quả phụ thuộc người dùng gõ đúng dấu hay không: "Dương Hải Yến" và "Duong Hai Yen" chỉ giống nhau 0,32.
5. **Hàm ý tài chính**: nếu dùng embedding để khớp tên khách hàng (KYC, đối chiếu danh sách cấm vận), model tiếng Anh coi "Trần" và
   "Tran" là một, còn model đa ngôn ngữ có thể bỏ sót khi dữ liệu không dấu. Nên chuẩn hoá tên (bỏ dấu, viết thường) trước khi embed,
   và không dùng riêng cosine embedding để kết luận hai tên là cùng một người.
