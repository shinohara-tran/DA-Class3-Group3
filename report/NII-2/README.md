## Kiểm thử đầu vào RAG

Bảng CSV so sánh giao diện gốc f03d2b7 và bản đã sửa bằng Streamlit AppTest. Hàm ask được thay bằng hàm kiểm thử để ghi nhận có chuyển truy vấn sang RAG hay không. Không đánh giá chất lượng câu trả lời của mô hình.

BGE nhỏ bản tiếng Anh v1.5 giới hạn 512 token kể cả hai token đặc biệt. Chuỗi lặp từ risk 510 lần vừa đủ 512 token, 511 lần thành 513. Câu vượt giới hạn được yêu cầu chia nhỏ. Quy ước dưới 3 từ thì gợi ý bổ sung. Có thể đặt biến BGE_TOKENIZER trỏ tới tokenizer.json khi chạy ngoại tuyến.

![NII-2-long](NII-2-long.jpg)

![NII-2-short](NII-2-short.jpg)

[NII-2.csv](NII-2.csv)
