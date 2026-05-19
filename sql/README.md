# SQL Scripts - Khảo sát cấu trúc database `nbk2020_it`

Mục đích: chạy thủ công để lấy thông tin schema làm tài liệu cho việc thiết kế API.

## Thứ tự chạy

| File | Nội dung | Khi nào dùng |
|------|----------|--------------|
| [01_list_tables.sql](01_list_tables.sql) | Danh sách tables + view + row count ước tính | Tổng quan: DB có bao nhiêu bảng |
| [02_list_columns.sql](02_list_columns.sql) | Danh sách cột của mọi table (type, nullable, default, comment) | Biết cấu trúc từng table |
| [03_list_primary_keys.sql](03_list_primary_keys.sql) | Primary key của mỗi table | Build endpoint `/api/{table}/{id}` |
| [04_list_foreign_keys.sql](04_list_foreign_keys.sql) | Foreign keys + on update/delete | Hiểu quan hệ giữa các bảng |
| [05_list_indexes.sql](05_list_indexes.sql) | Indexes của các tables | Cột nào nên cho phép filter/sort |
| [06_full_schema_overview.sql](06_full_schema_overview.sql) | **All-in-one**: mỗi cột kèm PK/FK/Index/Nullable/Comment | Dùng làm tài liệu chính |

> **Gợi ý:** Nếu lười chạy lần lượt, chạy thẳng file `06_full_schema_overview.sql` là đủ cho ~80% công việc.

## Cách chạy

### Option 1: Dùng `psql` (command line)

```bash
psql -h <host> -U <user> -d nbk2020_it -f 01_list_tables.sql
```

Hoặc kết nối rồi dùng `\i`:
```sql
\c nbk2020_it
\i 01_list_tables.sql
```

### Option 2: Dùng DBeaver / pgAdmin / DataGrip

1. Connect vào database `nbk2020_it`
2. Mở file `.sql`
3. Chạy (F5 trong DBeaver / Execute trong pgAdmin)

### Option 3: Export ra CSV để làm tài liệu

Trong `psql`, dùng `\copy`:

```sql
\copy (SELECT ... -- paste query từ file 06 vào đây ...) TO 'schema_overview.csv' CSV HEADER
```

Hoặc đơn giản hơn: trong DBeaver, sau khi chạy query, right-click kết quả → **Export Data** → chọn CSV/Excel.

## Lưu ý

- Các script chỉ **READ** (SELECT), không ghi gì vào DB → an toàn để chạy trên DB production.
- Các script loại trừ schema hệ thống (`pg_catalog`, `information_schema`) - chỉ lấy schema do người dùng tạo (thường là `public`).
- Trường `estimated_row_count` ở file 01 là ước tính (từ `pg_class.reltuples`), không phải số chính xác. Nếu cần chính xác, bỏ comment block ở mục 1.2.
