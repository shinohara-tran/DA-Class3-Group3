## Kiểm tra mất kết nối và khoảng trống giao dịch

Đã dùng Redpanda v26.3.2 cô lập tại cổng 29192. Các nến BTC/USD 1 phút là dữ liệu kiểm thử được đưa vào crypto.ohlcv, không phải giá thị trường. Ứng dụng giữ thời gian GMT+7, ngắt đường VWAP ở khoảng thiếu và báo thời gian tính từ cuối nến gần nhất. Thời gian này chỉ phản ánh dữ liệu đã nhận.

Lần 1 kiểm tra bộ đọc bằng docker stop và docker start. Log ghi nhận 10 nến, 10 khi mất kết nối, rồi 12 sau khi tự nối lại.

Lần 2 kiểm tra trên giao diện. Trước khi tắt có 12 nến. Trong lúc tắt có cảnh báo tự nối lại và vẫn giữ nến cuối lúc 22 giờ 04. Sau khi bật, gửi thêm 2 nến, giao diện hiện 14 nến mà không bấm kết nối lại. Bộ đếm 26 bản tin bao gồm 12 bản tin cũ được đọc lại. Khóa thời gian loại trùng. Khoảng 21 giờ 50 đến 21 giờ 54 không có nến và không được điền giả.

![NIII-3-after](NIII-3-after.jpg)

![NIII-3-before](NIII-3-before.jpg)

![NIII-3-off](NIII-3-off.jpg)

[redpanda.txt](redpanda.txt)
