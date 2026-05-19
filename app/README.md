# API Documentation Generator (Multi-table)

Python script đọc schema của **nhiều table** PostgreSQL → xuất ra **1 file Excel** mô tả thiết kế REST API cho từng table.

## Cấu trúc file Excel xuất ra

| Sheet | Nội dung |
|-------|----------|
| **Mục lục** | Danh sách tất cả endpoint (clickable link tới sheet của từng table) |
| **Quy ước chung** | Base URL, auth, pagination, sorting, response wrapper, error codes — **dùng chung cho mọi API**, không lặp lại ở từng table |
| **`<table_name>`** | Mỗi table 1 sheet, gồm 3 mục: A. Endpoint info, B. Input params (id, name), C. Output (full columns) |

→ Với 3 table: **5 sheet**. Với 30 table: **32 sheet**. Không lặp lại convention chung.

## Cài đặt

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
notepad .env
```

Trong `.env`, quan trọng nhất là 2 dòng:

```
# Test trước với 3 table
TABLE_NAMES=t_series_head,t_series_detail,t_master_item

# Hoặc để TRỐNG để generate cho TẤT CẢ table trong schema:
# TABLE_NAMES=
```

## Chạy

```powershell
python main.py
```

Output console:
```
Connecting to localhost:5434/pimlus2020 ...
  Using TABLE_NAMES from env: 3 table(s)
  - Reading metadata for 't_series_head' ... 12 columns -> sheet 't_series_head'
  - Reading metadata for 't_series_detail' ... 8 columns -> sheet 't_series_detail'
  - Reading metadata for 't_master_item' ... 15 columns -> sheet 't_master_item'
Building Excel workbook ...
[OK] Đã tạo tài liệu cho 3 table(s): D:\...\output\API_doc_pimlus2020_20260519_HHMMSS.xlsx
```

## Cấu hình `.env`

| Biến | Mô tả |
|------|-------|
| `DB_HOST` / `DB_PORT` / `DB_NAME` / `DB_USER` / `DB_PASSWORD` | Kết nối PostgreSQL |
| `DB_SCHEMA` | Schema chứa table (mặc định `public`) |
| `TABLE_NAMES` | Danh sách table cần doc, cách nhau bằng `,`. Để trống = auto-discover toàn schema |
| `MAX_TABLES` | Giới hạn số table tối đa (an toàn cho auto-discover). `0` = không giới hạn |
| `API_BASE_URL` | Base URL hiển thị trong tài liệu, vd: `https://api.example.com/v1` |
| `API_AUTH_REQUIRED` | `true` / `false` — có yêu cầu auth không |
| `API_ENDPOINT_PATTERN` | Mẫu URL, `{table}` sẽ được thay bằng tên table. Mặc định: `/api/{table}` |

## Mở rộng

### Thêm tham số input cho riêng từng table

Mở [main.py](main.py), tìm hàm `build_table_sheet()`, sửa block `B. Input parameters`:

```python
rows=[
    ["id",   "integer", "Không", "-", "Lọc theo ID chính.", f"{endpoint_for(table)}?id=1"],
    ["name", "string",  "Không", "-", "Tìm gần đúng theo tên.", f"{endpoint_for(table)}?name=abc"],
    # Thêm dòng mới ở đây
    ["status", "string", "Không", "-", "Filter theo status.", "?status=active"],
],
```

Nếu muốn input params khác nhau theo từng table, có thể tạo dict map `{table_name: [params]}` và lookup trong hàm.

### Đổi style Excel

Sửa block `EXCEL STYLES` đầu file (màu, font, border).

### Đổi convention chung (pagination, error codes)

Sửa hàm `build_conventions_sheet()`.

## Troubleshooting

| Lỗi | Cách fix |
|-----|----------|
| `Không kết nối được DB` | Sai credentials trong `.env`, hoặc DB chưa chạy |
| `SKIP (...)` ở 1 table | Table không tồn tại trong `DB_SCHEMA` — kiểm tra lại tên/schema |
| Sheet name bị truncate | Tên table > 31 ký tự (giới hạn Excel) — script tự cắt + thêm suffix nếu trùng |
| Quá nhiều sheet (Excel chậm) | Tách `TABLE_NAMES` thành nhiều batch (vd: 30 table/file) |
