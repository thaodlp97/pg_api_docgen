# Quy tắc generate tài liệu API

> File này ghi rõ **toàn bộ rule** mà script [app/main.py](../app/main.py) áp dụng khi sinh file Excel tài liệu API từ database PostgreSQL.
>
> Dùng làm reference khi: (1) review output, (2) mở rộng generator, (3) onboard người mới, (4) trao đổi với khách hàng về convention.

---

## Mục lục

1. [Tổng quan luồng generate](#1-tổng-quan-luồng-generate)
2. [Cấu trúc file Excel output](#2-cấu-trúc-file-excel-output)
3. [Quy tắc đặt tên URL endpoint](#3-quy-tắc-đặt-tên-url-endpoint)
4. [Quy tắc nội dung mỗi sheet table](#4-quy-tắc-nội-dung-mỗi-sheet-table)
5. [Quy tắc Input Parameters (chuẩn RESTful)](#5-quy-tắc-input-parameters-chuẩn-restful)
6. [Quy tắc Output / Response](#6-quy-tắc-output--response)
7. [Mapping kiểu dữ liệu PostgreSQL → API](#7-mapping-kiểu-dữ-liệu-postgresql--api)
8. [Quy tắc Sample Data](#8-quy-tắc-sample-data)
9. [Quy ước chung (sheet "Quy ước chung")](#9-quy-ước-chung-sheet-quy-ước-chung)
10. [Quy tắc tên sheet Excel](#10-quy-tắc-tên-sheet-excel)
11. [Cấu hình qua `.env`](#11-cấu-hình-qua-env)

---

## 1. Tổng quan luồng generate

```
.env  ─────►  Đọc config (DB, prefix, pattern URL, danh sách table)
                  │
                  ▼
PostgreSQL  ──►  Kết nối, đọc metadata:
                  - Danh sách tables (auto-discover hoặc theo TABLE_NAMES)
                  - Comment của table
                  - Danh sách columns + kiểu + PK + index + comment
                  - 2 dòng sample data (SELECT * LIMIT 2)
                  │
                  ▼
openpyxl   ────►  Build workbook:
                  - Sheet "Mục lục"
                  - Sheet "Quy ước chung"
                  - 1 sheet / table
                  │
                  ▼
output/API_doc_<db>_<timestamp>.xlsx
```

---

## 2. Cấu trúc file Excel output

| # | Sheet | Số lượng | Nội dung |
|---|-------|----------|----------|
| 1 | **Mục lục** | 1 | Danh sách tất cả endpoint, clickable link sang sheet table |
| 2 | **Quy ước chung** | 1 | Base URL, auth, pagination, sorting, response wrapper, HTTP status codes, error format |
| 3 | **`<table_name>`** | N | Mỗi table 1 sheet — endpoint info + input + output + sample |

**Nguyên tắc:** convention chung chỉ ghi 1 lần ở sheet "Quy ước chung". Sheet table chỉ chứa phần ĐẶC TRƯNG riêng của table đó.

### 2.1. Cấu trúc sheet "Mục lục"

9 cột: **STT** | **Method** | **Endpoint URL** | **Table** | **Table Temp** | **Sensitive** | **Sheet** | **Mô tả** | **Số cột**

| Cột | Mô tả |
|-----|-------|
| **Endpoint URL** | URL đã transform, luôn lowercase |
| **Table** | Tên table thô (giữ nguyên case) |
| **Table Temp** | `Yes` nếu là table tạm — phát hiện qua **2 cách**: (1) auto-detect: tên (lowercase) chứa `temp_` hoặc `tmp_`; (2) đánh dấu thủ công qua env `EXTRA_TEMP_TABLES`. Dùng để filter ra các bảng tạm và loại bỏ khi design API. |
| **Sensitive** | `Yes` nếu table nằm trong env `SENSITIVE_TABLES` — chứa thông tin nhạy cảm của khách hàng (email, name, phone, password...). **Toàn bộ row sẽ được highlight đỏ nhạt (`#FFE0E0`)** để dễ nhận biết khi review. |
| **Sheet** | Tên sheet trong workbook (clickable, jump tới chi tiết) |

Sheet này có **auto-filter** trên header → dễ dàng filter cột "Table Temp = Yes" hoặc "Sensitive = Yes".

**Quy tắc ưu tiên fill background:** sensitive (đỏ nhạt) > zebra stripe (xám nhạt). Nếu 1 row vừa sensitive vừa ở vị trí even → vẫn hiển thị đỏ nhạt.

### 2.2. Column width cho sheet table chi tiết

| Cột | Width | Pixels (xấp xỉ) | Lý do |
|-----|-------|-----------------|-------|
| A | 22 | ~180 | Label section A (right-aligned) |
| **B** | **37** | **300** | Value section A (URL, mô tả dài) — **cố định bằng `column_dimensions["B"].width = 37` ở cuối hàm** để không bị section B/C override |
| C | 14 | ~115 | Nullable / Bắt buộc |
| D | 18 | ~150 | Default / Đặc tính |
| E | 26 | ~215 | Default value |
| F | 45 | ~370 | Mô tả / Ví dụ URL |

---

## 3. Quy tắc đặt tên URL endpoint

### 3.1. Biến đổi `table_name` → `resource_name` (URL-friendly)

| Bước | Logic |
|------|-------|
| 1 | **Lowercase** toàn bộ tên table (URL luôn in thường, dù table viết hoa) |
| 2 | Strip **1 prefix đầu tiên** match với `TABLE_PREFIXES_TO_STRIP` (mặc định: `c_`, `m_`, `t_`) — so sánh case-insensitive |
| 3 | Đổi mọi `_` còn lại thành `-` |

> Chỉ strip **đúng 1 prefix**, không đệ quy. Vd `t_m_xyz` → `m_xyz` (không tiếp tục strip `m_`).

### 3.2. Bảng ví dụ

| Table name | Resource name | Giải thích |
|------------|---------------|------------|
| `t_series_head` | `series-head` | strip `t_`, đổi `_` → `-` |
| `T_SERIES_HEAD` | `series-head` | lowercase trước, sau đó strip `t_`, đổi `_` → `-` |
| `m_user_role` | `user-role` | strip `m_`, đổi `_` → `-` |
| `c_config` | `config` | strip `c_`, không còn `_` |
| `users` | `users` | không prefix, không `_` |
| `User_Profile` | `user-profile` | lowercase, đổi `_` → `-` |
| `tx_log` | `tx-log` | `tx_` không trong list → giữ, đổi `_` → `-` |
| `t_m_xyz` | `m-xyz` | strip `t_` (chỉ 1 lần), đổi `_` → `-` |

### 3.3. Pattern URL

Cấu hình qua env `API_ENDPOINT_PATTERN`, hỗ trợ 2 placeholder:

| Placeholder | Giá trị | Khi nào dùng |
|-------------|---------|--------------|
| `{resource}` | Tên đã transform | **Mặc định — khuyến nghị** |
| `{table}` | Tên table thô | Khi muốn URL giữ nguyên tên DB |

**Default:** `/api/entities/{resource}` → `/api/entities/series-head`

---

## 4. Quy tắc nội dung mỗi sheet table

Mỗi sheet table có **đúng 4 section A, B, C, D**, theo thứ tự:

| Section | Tiêu đề | Nội dung | Nguồn dữ liệu |
|---------|---------|----------|---------------|
| **A** | THÔNG TIN ENDPOINT | Method, URL, Table, Auth, Success status, số dòng ước tính | Config + `pg_class.reltuples` |
| **B** | THAM SỐ ĐẦU VÀO | Query parameters theo PK của table + note RESTful | `information_schema` + PK constraint |
| **C** | KẾT QUẢ TRẢ VỀ | Cấu trúc 1 phần tử trong `data[]` — toàn bộ cột của table | `information_schema.columns` |
| **D** | VÍ DỤ RESPONSE 200 | JSON sample với 1-2 dòng data thật từ table | `SELECT * FROM <table> LIMIT 2` |

**Phía trên section A** có:
- Tiêu đề lớn: `GET <URL>`
- Mô tả: comment của table (italic, xám)
- Link `<< Về mục lục` để quay về sheet "Mục lục"

---

## 5. Quy tắc Input Parameters (chuẩn RESTful)

### 5.1. Nguyên tắc cốt lõi

> **TẤT CẢ query parameters đều OPTIONAL.**
> Nếu không truyền bất kỳ param nào → API trả về **TOÀN BỘ bản ghi** (có phân trang).

Note này hiện ngay dưới tiêu đề section B trong mỗi sheet table.

### 5.2. Param "đặc trưng theo table" (section B của sheet table)

Generate dựa trên **Primary Key** của table:

| Trường hợp | Output trong tài liệu |
|------------|----------------------|
| Table có 1 PK | 1 dòng param theo tên PK thật. Vd PK `series_id` → param `series_id` |
| Table có composite PK (nhiều cột) | Liệt kê từng cột PK thành dòng riêng |
| Table KHÔNG có PK | Hiện 1 dòng note: "Table này không có Primary Key. Hãy tự bổ sung tham số filter phù hợp sau." |

**Ví dụ value trong cột "Ví dụ":**
- Nếu PK kiểu số (integer/numeric/...) → `?<pk>=1`
- Nếu PK kiểu string (varchar/text/...) → `?<pk>=abc`

### 5.3. Param chung (sheet "Quy ước chung")

Không lặp lại ở từng sheet table. Chỉ ghi 1 lần:

| Nhóm | Params | Default | Max |
|------|--------|---------|-----|
| **Pagination** | `page`, `limit` | `1`, `20` | `limit ≤ 100` |
| **Sorting** | `sort`, `order` | `id`, `asc` | — |
| **Field selection** | `fields` | (tất cả) | — |

---

## 6. Quy tắc Output / Response

### 6.1. Response wrapper (chuẩn cho mọi list endpoint)

```json
{
  "data":  [ {...}, {...} ],
  "meta":  { "page": 1, "limit": 20, "total": 156, "total_pages": 8 },
  "links": { "self": "...", "first": "...", "prev": null, "next": "...", "last": "..." }
}
```

Cấu trúc này ghi 1 lần ở sheet "Quy ước chung". Không lặp lại ở sheet table.

### 6.2. Cấu trúc 1 phần tử trong `data[]` (section C của sheet table)

Bảng 6 cột:

| Cột | Mô tả | Nguồn |
|-----|-------|-------|
| **Field** | Tên field trong JSON. Cột PK có hậu tố ` (PK)` và in đậm đỏ | `column_name` |
| **Kiểu** | JSON type (xem [mục 7](#7-mapping-kiểu-dữ-liệu-postgresql--api)) | `data_type` |
| **Nullable** | `Có` / `Không` | `is_nullable` |
| **Đặc tính** | `PK` / `indexed` / cả 2 / rỗng | PK constraint + `pg_index` |
| **Default** | Giá trị mặc định nếu có | `column_default` |
| **Mô tả** | Comment của cột trong DB | `col_description()` |

### 6.3. Đặt tên field

- **Giữ NGUYÊN** tên column trong DB (không transform).
- Mặc định DB dùng `snake_case` (vd: `created_at`, `user_id`) → JSON cũng dùng `snake_case`.
- Khác với URL (kebab-case), JSON field theo convention `snake_case`.

---

## 7. Mapping kiểu dữ liệu PostgreSQL → API

Bảng tra cứu nằm trong code (biến `PG_TO_API_TYPE` trong [app/main.py](../app/main.py)).

| PostgreSQL | API type | Ghi chú |
|------------|----------|---------|
| `smallint`, `integer`, `bigint`, `serial`, `bigserial` | `integer` | |
| `real`, `double precision` | `number` | Float |
| `numeric(p,s)`, `decimal`, `money` | `string (decimal p,s)` | Trả về dạng string để tránh sai số float ở client |
| `boolean` | `boolean` | |
| `character varying(N)`, `character(N)` | `string (max N)` | Hiển thị độ dài tối đa |
| `text`, `citext` | `string` | |
| `date` | `string (date, YYYY-MM-DD)` | |
| `time [with/without time zone]` | `string (time, HH:MM:SS[Z])` | |
| `timestamp [with/without time zone]` | `string (datetime, ISO 8601)` | Vd: `2026-05-19T10:00:00Z` |
| `interval` | `string (interval)` | |
| `uuid` | `string (uuid)` | |
| `json`, `jsonb` | `object` | |
| `bytea` | `string (base64)` | |
| Array (`integer[]`, `text[]`...) | `array` | |
| Enum (USER-DEFINED) | `string (enum)` | |
| Khác (chưa map) | `string` | Fallback an toàn |

---

## 8. Quy tắc Sample Data

### 8.1. Cách lấy

- Query: `SELECT * FROM "<schema>"."<table>" LIMIT 2`
- Convert sang JSON-friendly trước khi serialize.

### 8.2. Quy tắc convert

| Kiểu Python | Convert thành |
|-------------|---------------|
| `None` | `null` (JSON) |
| `datetime` / `date` / `time` | `.isoformat()` → string ISO 8601 |
| `Decimal` | `str(value)` — string để giữ chính xác |
| `bytes` | Literal `"<binary>"` (không hiển thị raw binary) |
| `dict` / `list` | Giữ nguyên (sẽ thành nested JSON) |
| Khác | Giữ nguyên |

### 8.3. Hiển thị

- JSON formatted đẹp (`indent=2`, `ensure_ascii=False`).
- Font monospace (Consolas), background xám nhạt, có border.
- Wrap trong cấu trúc `{ data, meta, links }` chuẩn.
- `meta.total` lấy từ `pg_class.reltuples` (ước tính), `total_pages` = `ceil(total / 20)`.

### 8.4. Trường hợp table trống

Hiện note: *"(Table trống — chưa có data thật để làm ví dụ. Cấu trúc response vẫn theo wrapper ở sheet 'Quy ước chung'.)"*

---

## 9. Quy ước chung (sheet "Quy ước chung")

Sheet này ghi mọi thứ **dùng chung cho mọi API**, không lặp lại ở từng sheet table.

| Section | Nội dung |
|---------|----------|
| **A** | Base URL + Authentication + Content-Type + Rate Limit |
| **B** | Pagination — `page`, `limit` |
| **C** | Sorting — `sort`, `order` |
| **D** | Field selection — `fields` |
| **E** | Response wrapper (JSON sample + bảng mô tả từng field của wrapper) |
| **F** | HTTP Status Codes (200, 400, 401, 403, 404, 429, 500) |
| **G** | Error response format (`{ error: { code, message, details } }`) |

### 9.1. Error code chuẩn

| HTTP Status | Error Code |
|-------------|-----------|
| 400 | `VALIDATION_ERROR` |
| 401 | `UNAUTHORIZED` |
| 403 | `FORBIDDEN` |
| 404 | `RESOURCE_NOT_FOUND` |
| 429 | `RATE_LIMIT_EXCEEDED` |
| 500 | `INTERNAL_ERROR` |

---

## 10. Quy tắc tên sheet Excel

Excel có ràng buộc khắt khe về tên sheet, generator tự xử lý:

| Rule | Cách áp dụng |
|------|--------------|
| Tối đa 31 ký tự | Truncate phần đuôi |
| Không chứa `\ / ? * [ ] :` | Thay bằng `_` |
| Phải unique trong workbook | Nếu trùng → thêm hậu tố `_2`, `_3`, ... |
| Không được rỗng | Fallback thành `Sheet` |

> Sheet name = **tên table thô** (vd: `t_series_head`), KHÔNG transform. Mục đích: dễ tìm/match với DB. URL transform chỉ áp dụng trong nội dung sheet.

---

## 11. Cấu hình qua `.env`

| Biến | Mặc định | Mô tả |
|------|----------|-------|
| `DB_HOST` | `localhost` | Host PostgreSQL |
| `DB_PORT` | `5434` | Port |
| `DB_NAME` | `pimlus2020` | Tên database |
| `DB_USER` | `postgres` | User |
| `DB_PASSWORD` | `123456` | Password |
| `DB_SCHEMA` | `public` | Schema chứa table |
| `TABLE_NAMES` | (rỗng) | Danh sách table cần generate (CSV). Rỗng = auto-discover toàn schema |
| `MAX_TABLES` | `0` | Giới hạn số table tối đa khi auto-discover. `0` = không giới hạn |
| `API_BASE_URL` | `https://api.example.com/v1` | Base URL hiển thị trong tài liệu |
| `API_AUTH_REQUIRED` | `true` | Có yêu cầu Bearer Token không |
| `API_ENDPOINT_PATTERN` | `/api/entities/{resource}` | Mẫu URL. Hỗ trợ `{resource}` và `{table}` |
| `TABLE_PREFIXES_TO_STRIP` | `c_,m_,t_` | Prefix bị strip khỏi tên table khi build URL |
| `SENSITIVE_TABLES` | (rỗng) | CSV — danh sách table chứa thông tin nhạy cảm (email, name...). Row trong "Mục lục" được highlight đỏ nhạt |
| `EXTRA_TEMP_TABLES` | (rỗng) | CSV — danh sách table tạm thời bổ sung (cho các bảng tạm không có pattern `temp_`/`tmp_`) |

---

## Kiểm tra nhanh (smoke test sau khi generate)

Sau khi chạy `python main.py`, mở file Excel và check:

- [ ] Sheet "Mục lục" có đủ N dòng (= số table generate)
- [ ] Click vào tên sheet trong "Mục lục" jump được sang đúng sheet table
- [ ] Mỗi sheet table có đủ 4 section A/B/C/D
- [ ] URL trong section A đã được transform (vd: `/api/entities/series-head`, không phải `/api/t_series_head`)
- [ ] Section B hiển thị PK column thật của table (không phải `id` cứng)
- [ ] Section C liệt kê đủ tất cả cột của table
- [ ] Section D có JSON sample với data thật (hoặc note nếu table trống)
- [ ] Sheet "Quy ước chung" có đủ 7 mục A-G
- [ ] Link `<< Về mục lục` ở mỗi sheet table hoạt động

---

## Khi cần mở rộng

| Muốn thêm/sửa gì | Sửa ở đâu |
|------------------|-----------|
| Thêm input param chung mới (vd `filter`) | `build_conventions_sheet()` trong [main.py](../app/main.py) |
| Thêm input param riêng cho 1 table | `build_table_sheet()` — section B, hoặc tạo dict map `{table: [params]}` |
| Đổi style Excel (màu, font, border) | Block `EXCEL STYLES` đầu file |
| Thêm 1 section mới trong sheet table | Thêm vào `build_table_sheet()` sau section D |
| Map thêm PostgreSQL type mới | Dict `PG_TO_API_TYPE` |
| Thêm 1 sheet tổng thể (vd: ERD, glossary) | Thêm hàm `_build_xxx_sheet()` và gọi trong `generate_documentation()` |
