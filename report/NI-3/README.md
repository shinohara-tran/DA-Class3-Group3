## Độ trung thực của hình chiếu tên

PCA 2D giữ 48,25% phương sai và 15/21 vị trí hàng xóm (71,43%). PCA 3D giữ 65,28% phương sai và 16/21 vị trí (76,19%). Với Đinh Thanh Tùng, số hàng xóm giữ được tăng từ 2 lên 3. Nên dùng cosine 384 chiều để chốt thứ hạng vì ngay cả hình 3D cũng mất 5 vị trí.

CSV dùng 7 tên gốc. Mỗi tên so sánh hai tập gồm 3 tên gần nhất theo cosine gốc và khoảng cách Euclid trên hình, bỏ chính nó. Khi thêm Tran Minh Hoang như trong ảnh, app giữ phép chiếu đã khớp trên 7 tên, tính độ trùng trên cả 8 điểm nên cho 70,8% và 75,0%. Cảnh báo khi tên mới hoặc trung bình toàn bộ giữ dưới 2/3.

t-SNE giữ 61,90% ở 2D và 47,62% ở 3D. Dùng perplexity 2, seed 42, khởi tạo PCA và phương pháp exact. Mẫu nhỏ, một lần chạy, chưa đủ kết luận chung. t-SNE không đo tỷ lệ phương sai như PCA.

[NI-3.csv](NI-3.csv)

![NI-3](NI-3.jpg)
