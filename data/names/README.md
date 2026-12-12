# Vector tên cho Phần I

Mỗi người 1 file JSON, đặt tên theo người: `hoang.json`, `binh.json`, `huy.json`, `tung.json`. Ba tên ngẫu nhiên để chung trong `random3.json` (task I03).

## Cách lấy vector

1. Mở https://taubyte.com/tools/embedder, chọn model **all-MiniLM-L6-v2 (384 dims)**.
2. Gõ họ tên đầy đủ, có dấu, bấm **Generate Embedding**.
3. Chụp màn hình cả trang, lưu vào `report/hinh_1_<số>_embed_<tên>.png`.
4. Bấm **Copy JSON**, dán vào file của mình rồi thêm các trường như mẫu dưới.

## Định dạng

```json
{
 "name": "Trần Minh Hoàng",
 "member": "Trần Hoàng",
 "model": "all-MiniLM-L6-v2",
 "tool": "https://taubyte.com/tools/embedder",
 "embedding": [-0.0452977, 0.1675585, ...]
}
```

- `name`: đúng chữ đã gõ vào ô Input Text.
- `embedding`: đủ 384 số, giữ nguyên như Copy JSON, không làm tròn.
- `random3.json` là một danh sách gồm 3 object như trên, bỏ trường `member`.
