# II02 và II03 — chuẩn bị môi trường RAG

## II02: LLM được chọn để chạy thử

- Backend đã chạy thử: Ollama local, model `qwen2.5:3b` theo gợi ý trong phân công.
- Python chung của nhóm: 3.11.
- Cấu hình smoke test: temperature 0, context 2048 token, tối đa 160 token đầu ra.
- Endpoint: `http://127.0.0.1:11434`.
- Đã sinh câu trả lời thật: đúng giá trị 120 triệu USD trong ngữ cảnh giả định, thời gian 7,961 giây. Model chưa ghi nguồn `[S1]` như prompt yêu cầu; cần xử lý và đánh giá tiếp trong II04. Đây chưa phải kiểm thử RAG đầy đủ.

Cài Ollama từ https://ollama.com/download/windows hoặc Windows Package Manager:

```powershell
winget install --exact --id Ollama.Ollama --source winget
```

Mở PowerShell mới sau khi cài, rồi:

```powershell
ollama pull qwen2.5:3b
python part2/smoke_llm.py --model qwen2.5:3b
```

Nếu Ollama chưa chạy, mở ứng dụng Ollama hoặc chạy `ollama serve` ở cửa sổ khác. Bài thử dùng dữ liệu giả định của Example Company để kiểm tra gọi model và trích nguồn, không phải kết quả đánh giá báo cáo SEC. Kết quả thực tế được lưu tại `part2/evidence/II02_llm_smoke.json`. Đọc lại câu trả lời, kiểm tra số 120 triệu USD và nguồn [S1]. Thời gian lần đầu có cả tải model vào bộ nhớ.

Nếu model thiếu RAM hoặc quá chậm, ghi lại lỗi và đánh giá lựa chọn model nhỏ hơn; không tự ghi task hoàn thành.

## II03: kiểm tra bộ dữ liệu cũ

Đã tìm thấy bản ZIP cuối trên máy Tùng. Ưu tiên tái sử dụng container và named volume hiện có, không index lại và không giải nén đè lên dữ liệu đang chạy.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File part2/check_qdrant.ps1 `
  -LegacyRepo 'DUONG_DAN_CHECKOUT_HYBRID_SEARCH_CU' `
  -ModelCache 'DUONG_DAN_FASTEMBED_CACHE_CU'
```

Script tìm container cũ, xác nhận `/qdrant/storage` là Docker volume, tránh mở hai Qdrant dùng cùng volume, xác nhận 14.022 point, rồi chạy nguyên bản `scripts/team/check_dense.py team_docs_final` bằng image cũ `hybrid-finance:da-index` với model cache cũ. Nếu tên container khác, truyền `-Container TEN_CONTAINER`.

Log được lưu tại `part2/evidence/II03_qdrant_check.txt`. Chỉ đánh dấu II03 xong khi log có đủ 14.022 point, không có Dense bằng 0/không hợp lệ, cosine mẫu đạt yêu cầu và dòng `OK` của `check_dense.py`.

Script giữ Qdrant chạy để phục vụ RAG. Cách kiểm tra dùng chung network của container nên không yêu cầu public port. Khi xây app chạy trên Windows cần cấu hình riêng đường kết nối; không giả định host đã truy cập được cổng 6333.

## Kết quả đã xác nhận ngày 16/12/2026 (giờ Việt Nam)

- I02d: đã tạo vector tên trên Taubyte, lưu `data/names/tung.json` và `report/hinh_1_2_embed_tung.jpg`.
- II02: đã cài Ollama và tải `qwen2.5:3b`; kết quả sinh thật nằm trong [II02_llm_smoke.json](../part2/evidence/II02_llm_smoke.json). Python 3.11.9, temperature 0, context 2048, tối đa 160 token. Đúng giá trị nhưng thiếu trích nguồn `[S1]`; chưa khẳng định tuân thủ nguồn.
- II03: chủ máy chạy script bằng PowerShell; container `topic3-team13-final-volume-db` dùng named volume `topic3-team13-final-vol`, đủ 14.022 point; không có Dense bằng 0; cosine của 6 mẫu đều 1,0; `check_dense.py` ra `OK`.
- Transcript gốc có dòng `II03 PASS` nhưng không lưu đầy đủ stdout của tiến trình Docker. [Đoạn kết quả terminal](../part2/evidence/II03_terminal_excerpt.txt) lưu phần chủ máy cung cấp trong hội thoại, ghi rõ nguồn; không phải log tự chạy lại bởi trợ lý.
- Lỗi connection refused ở lần thử đầu là lúc Qdrant chưa sẵn sàng. Lần thử sau thành công. Có cảnh báo qdrant-client 1.20.0 / server 1.14.0; cần đồng bộ phiên bản khi chuẩn hóa môi trường RAG.
