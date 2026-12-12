# Quy ước chung của nhóm

Nhóm trưởng Trần Hoàng chốt các quy ước dưới đây (thay cho buổi họp kick-off, task C03). Muốn đổi điều nào thì nhắn nhóm trưởng trước, rồi sửa file này.

## 1. Dữ liệu

- **5 coin:** BTC/USD, ETH/USD, SOL/USD, LTC/USD, DOGE/USD. Bình kiểm tra cả 5 có trên Alpaca (task III03). Coin nào thiếu thì Bình đề xuất coin thay và cập nhật dòng này.
- **Ký hiệu coin trong code và message:** viết như Alpaca, có dấu gạch chéo: `BTC/USD`.
- **Đơn vị giá:** USD.
- **Thời gian:** lưu và gửi theo UTC, dạng ISO 8601 (`2026-12-15T08:30:00Z`). Chỉ khi hiển thị trên dashboard và trong báo cáo mới đổi sang giờ Việt Nam (GMT+7).
- **Tên topic Redpanda:** `crypto.trades`, `crypto.ohlcv`, `crypto.alerts`, `news.raw`, `news.sentiment`. Các trường JSON của từng topic do Bình chốt trong `docs/schema.md` (task C02).

## 2. Thư mục

| Thư mục | Nội dung |
| --- | --- |
| `part1/` | Phần I: embedding tên, cosine, PCA |
| `part2/` | Phần II: RAG hỏi đáp tài liệu tài chính |
| `part3/` | Phần III: producer, Flink, sentiment, dự báo, dashboard |
| `data/names/` | Vector tên của Phần I (JSON, mỗi người 1 file) |
| `data/` | Dữ liệu nhỏ dùng chung. File lớn (`.sqlite`, bản ghi trades) không đưa lên git, gửi qua Drive |
| `docs/` | Quy ước, schema, ghi chú kỹ thuật |
| `report/` | Ảnh và bảng dùng cho báo cáo, đặt tên theo số hình (`hinh_3_2_kien_truc.png`) |

## 3. Đặt tên

- **File code:** chữ thường, nối bằng gạch dưới, không dấu: `news_producer.py`.
- **Ảnh cho báo cáo:** `hinh_<chương>_<số>_<mô tả>.png`, `bang_<chương>_<số>_<mô tả>.png`.
- **Notebook:** đặt theo phần, ví dụ `part1/embedding.ipynb`. Xoá output lớn trước khi commit.

## 4. Git

- **Mỗi người làm trên nhánh của mình**, đặt tên `<tên>/<mã task>-<mô tả ngắn>`, ví dụ `binh/III02-producer`, `huy/III07-flink-image`, `tung/II05-rag-app`, `hoang/III12-news`.
- **Không push thẳng vào `main`.** Mở pull request vào `main`, rồi **tự bấm Merge**, không cần chờ ai duyệt.
- **Ngoại lệ:** PR sửa file mà người khác dựa vào (`docs/schema.md`, `docker-compose.yml`, `docs/DECISIONS.md`) thì nhắn vào nhóm trước, chờ người dùng file đó đồng ý rồi mới merge.
- **Trước khi bắt đầu task mới:** `git checkout main && git pull`, rồi mới tạo nhánh mới từ `main`.
- **Commit message** ghi mã task ở đầu: `III02: producer gửi trades vào crypto.trades`.
- **Không commit file `.env`** hay bất kỳ khoá API nào. Khoá đặt trong `.env` ở máy mình, mẫu ở `.env.example`.
- Repo đã ép xuống dòng kiểu LF (`.gitattributes`), nên dùng máy Windows cũng không cần chỉnh gì thêm.

## 5. Môi trường

- **Python 3.11.** PyFlink chưa hỗ trợ mọi bản Python mới, nên cả nhóm dùng chung 3.11 cho chắc.
- Mỗi phần có `requirements.txt` riêng trong thư mục của phần đó.
- Redpanda, Flink chạy bằng Docker (`docker compose`).
