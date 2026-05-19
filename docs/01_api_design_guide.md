# Hướng dẫn thiết kế REST API chuẩn cho database `nbk2020_it`

> Mục tiêu: đưa ra một bộ quy ước (convention) thống nhất cho toàn bộ API, áp dụng được cho mọi table trong DB. Đọc xong file này là biết chính xác mỗi table cần bao nhiêu endpoint, đặt tên thế nào, input/output ra sao.

---

## Mục lục

1. [Triết lý thiết kế REST](#1-triết-lý-thiết-kế-rest)
2. [Mỗi table cần bao nhiêu endpoint?](#2-mỗi-table-cần-bao-nhiêu-endpoint)
3. [Quy tắc đặt tên URL](#3-quy-tắc-đặt-tên-url)
4. [HTTP methods - dùng method nào khi nào](#4-http-methods)
5. [Query parameters chuẩn](#5-query-parameters-chuẩn)
6. [Response format chuẩn](#6-response-format-chuẩn)
7. [HTTP status codes](#7-http-status-codes)
8. [Error format chuẩn](#8-error-format-chuẩn)
9. [Versioning](#9-versioning)
10. [Authentication & Authorization](#10-authentication--authorization)
11. [Tổng kết: checklist cho mỗi table](#11-tổng-kết-checklist-cho-mỗi-table)

---

## 1. Triết lý thiết kế REST

REST API hoạt động trên **resources** (tài nguyên), không phải **actions** (hành động).

| ❌ KHÔNG đúng REST | ✅ Đúng REST |
|---|---|
| `GET /api/getUsers` | `GET /api/users` |
| `POST /api/createUser` | `POST /api/users` |
| `POST /api/deleteUser?id=5` | `DELETE /api/users/5` |
| `GET /api/user_list` | `GET /api/users` |

**Nguyên tắc:**
- URL chỉ chứa **danh từ** (số nhiều), không chứa động từ
- Hành động được biểu đạt qua **HTTP method** (`GET`, `POST`, `PUT`, `PATCH`, `DELETE`)
- Mỗi resource có URL duy nhất, ổn định, có thể bookmark được

---

## 2. Mỗi table cần bao nhiêu endpoint?

### 2.1. Bộ chuẩn CRUD - **5 endpoint / table**

Đây là **bộ tối thiểu** cho một table thông thường (vd: `users`):

| # | Method | Endpoint | Mục đích | Tên gọi |
|---|--------|----------|----------|---------|
| 1 | `GET`    | `/api/users`        | Lấy danh sách (có phân trang/filter) | **List** |
| 2 | `GET`    | `/api/users/{id}`   | Lấy chi tiết 1 record | **Retrieve** / Detail |
| 3 | `POST`   | `/api/users`        | Tạo mới 1 record | **Create** |
| 4 | `PUT` hoặc `PATCH` | `/api/users/{id}` | Cập nhật record (toàn bộ / một phần) | **Update** |
| 5 | `DELETE` | `/api/users/{id}`   | Xóa record | **Delete** |

> **Note:** Nếu chỉ cần expose dữ liệu cho khách (read-only), thì chỉ cần 2 endpoint đầu: `List` + `Retrieve`. Đây có vẻ là use case hiện tại của bạn dựa trên prompt.

### 2.2. Endpoint mở rộng (tùy nhu cầu)

Khi cần, có thể thêm:

| Method | Endpoint | Mục đích |
|--------|----------|----------|
| `GET`  | `/api/users/count` | Đếm tổng số record (nhanh hơn list) |
| `GET`  | `/api/users/search?q=...` | Full-text search |
| `POST` | `/api/users/bulk` | Tạo nhiều record cùng lúc |
| `DELETE` | `/api/users/bulk` | Xóa nhiều record cùng lúc |
| `POST` | `/api/users/{id}/activate` | Action đặc biệt (không phải CRUD) |
| `GET`  | `/api/users/{id}/orders` | Lấy resource liên quan qua FK |

### 2.3. Quan hệ giữa các table (Nested resources)

Khi 2 table có FK với nhau (vd: `orders.user_id` → `users.id`), có 2 cách:

**Cách 1 — Filter trên list endpoint** (đơn giản, khuyến nghị):
```
GET /api/orders?user_id=5
```

**Cách 2 — Nested URL** (đẹp về mặt ngữ nghĩa nhưng nhiều endpoint hơn):
```
GET /api/users/5/orders
```

→ **Khuyến nghị:** dùng **Cách 1** trừ khi resource con không tồn tại độc lập (vd: `comments` của 1 `post`).

---

## 3. Quy tắc đặt tên URL

| Quy tắc | Đúng | Sai |
|---------|------|-----|
| Dùng số nhiều | `/users` | `/user` |
| Lowercase | `/users` | `/Users` |
| Dùng `-` ngăn từ (kebab-case) | `/order-items` | `/orderItems`, `/order_items` |
| Không có đuôi `.json`, `.xml` | `/users` | `/users.json` |
| Không động từ | `/users` | `/getUsers`, `/list-users` |
| ID nằm trong path | `/users/123` | `/users?id=123` |

**Map từ table name → endpoint name:**

| Table name (snake_case) | Endpoint (kebab-case, plural) |
|-------------------------|-------------------------------|
| `users`                 | `/api/users` |
| `product_categories`    | `/api/product-categories` |
| `order_items`           | `/api/order-items` |
| `user_profiles`         | `/api/user-profiles` |

---

## 4. HTTP methods

| Method   | Mục đích | Idempotent? | Safe? | Có body? |
|----------|----------|-------------|-------|----------|
| `GET`    | Đọc dữ liệu | ✅ Có | ✅ Có | ❌ Không |
| `POST`   | Tạo mới | ❌ Không | ❌ Không | ✅ Có |
| `PUT`    | Replace toàn bộ record | ✅ Có | ❌ Không | ✅ Có |
| `PATCH`  | Update một phần record | ❌ Không | ❌ Không | ✅ Có |
| `DELETE` | Xóa record | ✅ Có | ❌ Không | Thường không |

> - **Idempotent**: gọi 1 lần hay 100 lần đều cho kết quả như nhau.
> - **Safe**: không thay đổi state của server.

**Nên dùng `PUT` hay `PATCH`?**
- `PUT`: client gửi **toàn bộ** record (kể cả field không đổi). Đơn giản nhưng tốn băng thông.
- `PATCH`: client chỉ gửi **field cần thay đổi**. Tiết kiệm hơn nhưng phức tạp hơn ở server.
- → **Khuyến nghị:** dùng `PATCH` cho mọi update, trừ khi có lý do đặc biệt.

---

## 5. Query parameters chuẩn

Áp dụng cho mọi `GET /api/{resource}` (list endpoint).

### 5.1. Pagination (phân trang)

**Cách 1 — Offset-based** (phổ biến, dễ dùng):
```
GET /api/users?page=2&limit=20
```
| Param | Type | Default | Max | Mô tả |
|-------|------|---------|-----|-------|
| `page`  | integer | 1 | — | Số trang (bắt đầu từ 1) |
| `limit` | integer | 20 | 100 | Số record mỗi trang |

**Cách 2 — Cursor-based** (nhanh hơn cho dataset lớn):
```
GET /api/users?cursor=eyJpZCI6MTIzfQ&limit=20
```
→ **Khuyến nghị:** dùng **offset** cho đơn giản, chuyển sang **cursor** nếu table > 1 triệu dòng.

### 5.2. Filtering (lọc)

Lọc theo field bất kỳ — pattern: `?<field>=<value>`:
```
GET /api/users?status=active
GET /api/users?status=active&role=admin
```

Lọc nâng cao (operator):
```
GET /api/users?age[gte]=18&age[lte]=65
GET /api/orders?created_at[gte]=2025-01-01
GET /api/users?email[like]=%@gmail.com
```

| Operator | Ý nghĩa | SQL tương đương |
|----------|---------|-----------------|
| `[eq]`   | bằng (mặc định nếu không có operator) | `=` |
| `[ne]`   | khác | `<>` |
| `[gt]`   | lớn hơn | `>` |
| `[gte]`  | lớn hơn hoặc bằng | `>=` |
| `[lt]`   | nhỏ hơn | `<` |
| `[lte]`  | nhỏ hơn hoặc bằng | `<=` |
| `[in]`   | trong danh sách | `IN (...)` |
| `[like]` | match pattern | `LIKE` |

### 5.3. Sorting (sắp xếp)

```
GET /api/users?sort=created_at&order=desc
GET /api/users?sort=-created_at,name      # cú pháp gọn: prefix "-" = desc
```

| Param | Default | Mô tả |
|-------|---------|-------|
| `sort`  | PK (vd: `id`) | Cột để sort |
| `order` | `asc` | `asc` hoặc `desc` |

### 5.4. Field selection (chỉ lấy field cần)

Giảm payload bằng cách chỉ lấy field cần:
```
GET /api/users?fields=id,name,email
```

### 5.5. Search

```
GET /api/users?q=nguyen
```
→ Server tự quyết định search trên cột nào (thường là `name`, `email`...).

### 5.6. Tổng hợp - 1 request đầy đủ:

```
GET /api/users?page=1&limit=20&sort=-created_at&status=active&q=nguyen&fields=id,name,email
```

---

## 6. Response format chuẩn

### 6.1. List endpoint - `GET /api/users`

```json
{
  "data": [
    { "id": 1, "name": "Nguyen Van A", "email": "a@example.com" },
    { "id": 2, "name": "Tran Thi B",   "email": "b@example.com" }
  ],
  "meta": {
    "page": 1,
    "limit": 20,
    "total": 156,
    "total_pages": 8
  },
  "links": {
    "self":  "/api/users?page=1&limit=20",
    "first": "/api/users?page=1&limit=20",
    "prev":  null,
    "next":  "/api/users?page=2&limit=20",
    "last":  "/api/users?page=8&limit=20"
  }
}
```

### 6.2. Detail endpoint - `GET /api/users/{id}`

```json
{
  "data": {
    "id": 1,
    "name": "Nguyen Van A",
    "email": "a@example.com",
    "created_at": "2025-01-15T08:30:00Z"
  }
}
```

### 6.3. Create/Update - trả về resource vừa tạo/sửa

```json
{
  "data": {
    "id": 157,
    "name": "Le Van C",
    "email": "c@example.com",
    "created_at": "2026-05-19T10:00:00Z"
  }
}
```

### 6.4. Delete - trả về `204 No Content` (body rỗng)

### 6.5. Quy tắc về tên field & data type

| Quy tắc | Đúng | Sai |
|---------|------|-----|
| `snake_case` cho key | `created_at` | `createdAt`, `CreatedAt` |
| Timestamps theo ISO 8601 (UTC) | `"2026-05-19T10:00:00Z"` | `"19/05/2026"` |
| Boolean rõ ràng | `true` / `false` | `1` / `0`, `"yes"` |
| Số là number, không phải string | `42` | `"42"` |
| Field không có giá trị → `null`, không bỏ đi | `"phone": null` | (omit field) |
| Tiền tệ: dùng `decimal` dạng string để tránh sai số | `"price": "199.99"` | `199.99` (float) |

---

## 7. HTTP status codes

Chỉ cần nhớ ~8 codes này:

| Code | Tên | Khi nào dùng |
|------|-----|--------------|
| **200** | OK | Request thành công (GET, PUT, PATCH) |
| **201** | Created | Tạo mới thành công (POST) |
| **204** | No Content | Thành công nhưng không có body (DELETE) |
| **400** | Bad Request | Input sai (validation fail, query param sai) |
| **401** | Unauthorized | Chưa đăng nhập / token sai |
| **403** | Forbidden | Đã đăng nhập nhưng không có quyền |
| **404** | Not Found | Resource không tồn tại |
| **409** | Conflict | Conflict (vd: email đã tồn tại khi tạo user) |
| **422** | Unprocessable Entity | Validation fail (chi tiết hơn 400) |
| **500** | Internal Server Error | Lỗi server |

> **Lưu ý:** KHÔNG bao giờ trả `200 OK` kèm `{"error": "..."}` trong body. Status code phải phản ánh đúng kết quả.

---

## 8. Error format chuẩn

Mọi error response **phải có cùng cấu trúc** để client xử lý dễ:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Email không hợp lệ",
    "details": [
      { "field": "email", "issue": "must be a valid email address" }
    ]
  }
}
```

| Field | Bắt buộc | Mô tả |
|-------|----------|-------|
| `error.code`    | ✅ | Mã lỗi machine-readable (UPPER_SNAKE_CASE) |
| `error.message` | ✅ | Mô tả human-readable, ngắn gọn |
| `error.details` | ❌ | Chi tiết theo từng field (cho validation errors) |

**Một số code chuẩn nên dùng:**
- `VALIDATION_ERROR` - input sai
- `RESOURCE_NOT_FOUND` - không tìm thấy
- `UNAUTHORIZED` - chưa đăng nhập
- `FORBIDDEN` - không có quyền
- `DUPLICATE_RESOURCE` - tạo bị trùng
- `INTERNAL_ERROR` - lỗi server

---

## 9. Versioning

API **phải có version** ngay từ đầu để sau này nâng cấp không break client.

| Cách | Ví dụ | Đánh giá |
|------|-------|----------|
| URL path | `/api/v1/users` | ✅ Đơn giản, dễ thấy, dễ debug — **khuyến nghị** |
| Header   | `Accept: application/vnd.myapi.v1+json` | Đẹp về lý thuyết, khó dùng thực tế |
| Query    | `/api/users?version=1` | ❌ Tránh dùng |

→ **Khuyến nghị:** `/api/v1/users`. Khi có breaking change thì lên `v2`, giữ `v1` chạy song song trong thời gian deprecation.

---

## 10. Authentication & Authorization

| Cơ chế | Khi nào dùng |
|--------|--------------|
| **API Key** (header `X-API-Key`) | Server-to-server, internal, đơn giản |
| **JWT Bearer Token** (header `Authorization: Bearer <token>`) | Web/mobile app có user login — **phổ biến nhất** |
| **OAuth 2.0** | Khi cần third-party app truy cập thay user |
| **Không auth** | Chỉ cho public data (vd: `/api/products` public) |

**Khuyến nghị cho dự án này:** JWT Bearer Token nếu có user, hoặc API Key nếu chỉ là server-to-server.

**Rate limiting:** giới hạn request/phút theo IP hoặc API key. Trả về header:
```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 87
X-RateLimit-Reset: 1715000000
```

---

## 11. Tổng kết: checklist cho mỗi table

Với mỗi table trong DB `nbk2020_it`, đi qua checklist sau:

### Bước 1 — Quyết định scope
- [ ] Table này có expose ra API không? (Public / Internal / Sensitive)
- [ ] Cần CRUD đầy đủ hay chỉ read-only?
- [ ] Cột nào ẩn khỏi response? (password, internal_notes, ...)

### Bước 2 — Định nghĩa endpoints
Tối thiểu (read-only):
- [ ] `GET /api/v1/{resource}` — list
- [ ] `GET /api/v1/{resource}/{id}` — detail

CRUD đầy đủ:
- [ ] `POST /api/v1/{resource}` — create
- [ ] `PATCH /api/v1/{resource}/{id}` — update
- [ ] `DELETE /api/v1/{resource}/{id}` — delete

### Bước 3 — Với list endpoint, định nghĩa:
- [ ] Pagination params (`page`, `limit`)
- [ ] Filter params (cột nào cho phép filter — **chỉ cột có index**)
- [ ] Sort params (cột nào cho phép sort — **chỉ cột có index**)
- [ ] Search param `q` (nếu có)

### Bước 4 — Với từng endpoint, viết tài liệu:
- [ ] Mô tả ngắn gọn
- [ ] Authentication required?
- [ ] Request params/body schema
- [ ] Response 200 schema + example
- [ ] Error responses (400, 401, 404, ...)

### Bước 5 — Review
- [ ] Đặt tên URL theo convention (kebab-case, plural, lowercase)
- [ ] Đặt tên field response theo convention (snake_case)
- [ ] HTTP status codes đúng
- [ ] Error format thống nhất
- [ ] Không leak data nhạy cảm

---

## Phụ lục - Ví dụ hoàn chỉnh cho table `users`

Giả sử table `users` có các cột: `id`, `name`, `email`, `password_hash`, `status`, `created_at`, `updated_at`.

### Quyết định
- ✅ Expose ra API (public với auth)
- ✅ CRUD đầy đủ
- ❌ Ẩn `password_hash` khỏi response

### Endpoints

| Method | URL | Mô tả |
|--------|-----|-------|
| GET | `/api/v1/users` | List users (phân trang, filter theo `status`, sort theo `created_at`) |
| GET | `/api/v1/users/{id}` | Lấy chi tiết 1 user |
| POST | `/api/v1/users` | Tạo user mới |
| PATCH | `/api/v1/users/{id}` | Update user |
| DELETE | `/api/v1/users/{id}` | Xóa user |

### `GET /api/v1/users` - Chi tiết

**Auth:** Required (Bearer Token)

**Query params:**
| Name | Type | Required | Default | Mô tả |
|------|------|----------|---------|-------|
| `page`   | int    | no | 1 | Số trang |
| `limit`  | int    | no | 20 | Số record/trang (max 100) |
| `status` | string | no | — | Filter: `active` / `inactive` |
| `sort`   | string | no | `-created_at` | Sort field |
| `q`      | string | no | — | Search theo name/email |

**Response 200:**
```json
{
  "data": [
    {
      "id": 1,
      "name": "Nguyen Van A",
      "email": "a@example.com",
      "status": "active",
      "created_at": "2025-01-15T08:30:00Z",
      "updated_at": "2025-01-15T08:30:00Z"
    }
  ],
  "meta": { "page": 1, "limit": 20, "total": 156, "total_pages": 8 },
  "links": {
    "self": "/api/v1/users?page=1&limit=20",
    "next": "/api/v1/users?page=2&limit=20",
    "prev": null
  }
}
```

**Errors:**
- `401` nếu chưa đăng nhập
- `400` nếu query param sai (vd: `page=abc`)

---

> **Bước tiếp theo:** sau khi bạn chạy SQL ở [sql/](../sql/) và có schema thật, áp dụng checklist trên cho từng table → ra được tài liệu API đầy đủ. Nên viết bằng **OpenAPI 3.0 (Swagger)** thay vì Markdown thuần để có thể render UI cho khách xem trực quan.
