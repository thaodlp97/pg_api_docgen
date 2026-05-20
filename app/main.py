"""
API documentation generator (multi-table).

Đọc schema của NHIỀU table trong PostgreSQL → xuất ra 1 file Excel mô tả
thiết kế REST API cho từng table.

Cấu trúc file Excel:
    - Sheet "Mục lục"        : danh sách tất cả endpoint, link tới từng sheet
    - Sheet "Quy ước chung"  : pagination, response wrapper, error codes (dùng chung)
    - Sheet <table_name>     : mỗi table 1 sheet với endpoint + input + output

Cách dùng:
    pip install -r requirements.txt
    copy .env.example .env       (rồi sửa thông tin DB)
    python main.py
"""

from __future__ import annotations

import json
import os
import sys
from contextlib import contextmanager
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

import psycopg2
import psycopg2.extras
from dotenv import load_dotenv
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.workbook.workbook import Workbook as WorkbookType
from openpyxl.worksheet.worksheet import Worksheet


# ============================================================================
# CONFIG
# ============================================================================
load_dotenv()

DB_HOST     = os.getenv("DB_HOST", "localhost")
DB_PORT     = int(os.getenv("DB_PORT", "5434"))
DB_NAME     = os.getenv("DB_NAME", "dbtest2020")
DB_USER     = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD", "")
DB_SCHEMA   = os.getenv("DB_SCHEMA", "public")

# Danh sách table - nếu rỗng thì auto-discover toàn bộ schema
_tables_env = os.getenv("TABLE_NAMES", "").strip()
TABLE_NAMES: list[str] = (
    [t.strip() for t in _tables_env.split(",") if t.strip()] if _tables_env else []
)
MAX_TABLES = int(os.getenv("MAX_TABLES", "0"))  # 0 = không giới hạn

API_BASE_URL         = os.getenv("API_BASE_URL", "https://api.example.com/v1")
API_AUTH_REQUIRED    = os.getenv("API_AUTH_REQUIRED", "true").lower() == "true"
API_ENDPOINT_PATTERN = os.getenv("API_ENDPOINT_PATTERN", "/api/entities/{resource}")

# Các prefix sẽ bị strip khỏi tên table khi build URL.
# Vd: "t_series_head" → "series_head" → "series-head"
_prefixes_env = os.getenv("TABLE_PREFIXES_TO_STRIP", "c_,m_,t_").strip()
TABLE_PREFIXES_TO_STRIP: list[str] = (
    [p.strip() for p in _prefixes_env.split(",") if p.strip()] if _prefixes_env else []
)

# Danh sách tables chứa thông tin nhạy cảm (email, name, password...).
# So sánh case-insensitive. Row trong "Mục lục" sẽ được highlight đỏ nhạt.
_sensitive_env = os.getenv("SENSITIVE_TABLES", "").strip()
SENSITIVE_TABLES: set[str] = (
    {t.strip().lower() for t in _sensitive_env.split(",") if t.strip()}
    if _sensitive_env else set()
)

# Danh sách tables tạm thời được đánh dấu THỦ CÔNG
# (bổ sung cho rule auto-detect dựa trên 'temp_'/'tmp_').
_extra_temp_env = os.getenv("EXTRA_TEMP_TABLES", "").strip()
EXTRA_TEMP_TABLES: set[str] = (
    {t.strip().lower() for t in _extra_temp_env.split(",") if t.strip()}
    if _extra_temp_env else set()
)

OUTPUT_DIR = Path(__file__).resolve().parent.parent / "output"


def table_to_resource(table: str) -> str:
    """Convert tên table → tên resource trong URL.

    1. Lowercase toàn bộ tên (URL phải in thường dù table viết hoa).
    2. Strip 1 prefix trong TABLE_PREFIXES_TO_STRIP (so sánh case-insensitive).
    3. Đổi mọi underscore còn lại thành dấu gạch ngang.

    Ví dụ:
        t_series_head    → series-head
        T_SERIES_HEAD    → series-head      (lowercase trước khi strip)
        m_user_role      → user-role
        c_config         → config
        users            → users
        user_profile     → user-profile
        tx_log           → tx-log           (tx_ không nằm trong prefix list)
    """
    name = table.lower()
    for prefix in TABLE_PREFIXES_TO_STRIP:
        prefix_lower = prefix.lower()
        if name.startswith(prefix_lower):
            name = name[len(prefix_lower):]
            break
    return name.replace("_", "-")


def is_temp_table(table: str) -> bool:
    """Check table có phải dạng tạm thời không.

    Auto-detect: tên (lowercase) chứa 'temp_' hoặc 'tmp_'.
    Manual: tên (lowercase) nằm trong EXTRA_TEMP_TABLES — dùng cho các table
    tạm không có pattern naming chuẩn (vd: 't_req_queue_vnit', 'delete_series_approval').
    """
    lower = table.lower()
    if "temp_" in lower or "tmp_" in lower:
        return True
    return lower in EXTRA_TEMP_TABLES


def is_sensitive_table(table: str) -> bool:
    """Check table có chứa thông tin nhạy cảm của khách hàng (email, name...) không.

    Đối chiếu với danh sách SENSITIVE_TABLES (case-insensitive).
    """
    return table.lower() in SENSITIVE_TABLES


def endpoint_for(table: str) -> str:
    """Build URL endpoint cho 1 table.

    Pattern hỗ trợ 2 placeholder:
      - {resource} : tên đã được transform (strip prefix + dashes) — khuyến nghị
      - {table}    : tên table thô (giữ nguyên)
    """
    return (
        API_ENDPOINT_PATTERN
        .replace("{resource}", table_to_resource(table))
        .replace("{table}", table)
    )


# ============================================================================
# DATABASE
# ============================================================================
@contextmanager
def get_connection() -> Iterator[psycopg2.extensions.connection]:
    conn = psycopg2.connect(
        host=DB_HOST, port=DB_PORT, dbname=DB_NAME,
        user=DB_USER, password=DB_PASSWORD,
    )
    try:
        yield conn
    finally:
        conn.close()


def fetch_all_tables() -> list[str]:
    """Lấy danh sách tất cả tables trong DB_SCHEMA (không bao gồm view)."""
    sql = """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = %s
          AND table_type = 'BASE TABLE'
        ORDER BY table_name
    """
    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (DB_SCHEMA,))
            return [r[0] for r in cur.fetchall()]


def fetch_table_meta(table: str) -> dict[str, Any]:
    sql = """
        SELECT
            obj_description(c.oid, 'pg_class') AS table_comment,
            c.reltuples::bigint                AS estimated_rows
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, (DB_SCHEMA, table))
            row = cur.fetchone()
            return dict(row) if row else {"table_comment": None, "estimated_rows": 0}


def fetch_sample_rows(table: str, limit: int = 2) -> list[dict[str, Any]]:
    """Lấy vài dòng dữ liệu thật làm ví dụ response."""
    sql = f'SELECT * FROM "{DB_SCHEMA}"."{table}" LIMIT {int(limit)}'
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql)
            return [dict(r) for r in cur.fetchall()]


def fetch_columns(table: str) -> list[dict[str, Any]]:
    sql = """
        WITH pk_cols AS (
            SELECT kcu.column_name
            FROM information_schema.table_constraints tc
            JOIN information_schema.key_column_usage kcu
                ON  tc.constraint_name = kcu.constraint_name
                AND tc.table_schema    = kcu.table_schema
            WHERE tc.constraint_type = 'PRIMARY KEY'
              AND tc.table_schema = %(schema)s
              AND tc.table_name   = %(table)s
        ),
        indexed_cols AS (
            SELECT DISTINCT a.attname AS column_name
            FROM pg_class t
            JOIN pg_namespace n ON n.oid = t.relnamespace
            JOIN pg_index ix    ON t.oid = ix.indrelid
            JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = ANY(ix.indkey)
            WHERE n.nspname = %(schema)s AND t.relname = %(table)s
        )
        SELECT
            c.ordinal_position,
            c.column_name,
            c.data_type,
            c.character_maximum_length,
            c.numeric_precision,
            c.numeric_scale,
            c.is_nullable,
            c.column_default,
            col_description(pgc.oid, c.ordinal_position::int) AS column_comment,
            (pk.column_name IS NOT NULL)  AS is_pk,
            (idx.column_name IS NOT NULL) AS has_index
        FROM information_schema.columns c
        JOIN pg_class pgc      ON pgc.relname = c.table_name
        JOIN pg_namespace ns   ON ns.oid = pgc.relnamespace AND ns.nspname = c.table_schema
        LEFT JOIN pk_cols pk   ON pk.column_name = c.column_name
        LEFT JOIN indexed_cols idx ON idx.column_name = c.column_name
        WHERE c.table_schema = %(schema)s AND c.table_name = %(table)s
        ORDER BY c.ordinal_position
    """
    with get_connection() as conn:
        with conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor) as cur:
            cur.execute(sql, {"schema": DB_SCHEMA, "table": table})
            return [dict(r) for r in cur.fetchall()]


# ============================================================================
# TYPE MAPPING - PostgreSQL → JSON/API types
# ============================================================================
PG_TO_API_TYPE: dict[str, str] = {
    "smallint":   "integer",
    "integer":    "integer",
    "bigint":     "integer",
    "serial":     "integer",
    "bigserial":  "integer",
    "real":       "number",
    "double precision": "number",
    "numeric":    "string (decimal)",
    "money":      "string (decimal)",
    "boolean":    "boolean",
    "character varying": "string",
    "character":         "string",
    "text":              "string",
    "citext":            "string",
    "date":      "string (date, YYYY-MM-DD)",
    "time without time zone":      "string (time, HH:MM:SS)",
    "time with time zone":         "string (time, HH:MM:SSZ)",
    "timestamp without time zone": "string (datetime, ISO 8601)",
    "timestamp with time zone":    "string (datetime, ISO 8601)",
    "interval":  "string (interval)",
    "uuid":      "string (uuid)",
    "json":      "object",
    "jsonb":     "object",
    "bytea":     "string (base64)",
    "ARRAY":     "array",
    "USER-DEFINED": "string (enum)",
}


def map_api_type(col: dict[str, Any]) -> str:
    base = PG_TO_API_TYPE.get(col["data_type"], "string")
    if col["data_type"] in ("character varying", "character") and col["character_maximum_length"]:
        return f"string (max {col['character_maximum_length']})"
    if col["data_type"] == "numeric" and col["numeric_precision"]:
        scale = col["numeric_scale"] or 0
        return f"string (decimal {col['numeric_precision']},{scale})"
    return base


def is_numeric_type(col: dict[str, Any]) -> bool:
    return col["data_type"] in (
        "smallint", "integer", "bigint", "serial", "bigserial",
        "real", "double precision", "numeric", "money",
    )


def to_json_sample(value: Any) -> Any:
    """Convert giá trị từ DB → kiểu JSON-friendly cho example response."""
    if value is None:
        return None
    if isinstance(value, (datetime, date, time)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return "<binary>"
    if isinstance(value, (dict, list)):
        return value
    return value


# ============================================================================
# EXCEL STYLES
# ============================================================================
COLOR_PRIMARY   = "1F4E78"
COLOR_HEADER_BG = "4472C4"
COLOR_ALT_ROW   = "F2F2F2"
COLOR_SECTION   = "D9E1F2"
COLOR_LABEL     = "808080"
COLOR_LINK      = "0563C1"

FONT_TITLE   = Font(bold=True, size=16, color=COLOR_PRIMARY)
FONT_H2      = Font(bold=True, size=13, color=COLOR_PRIMARY)
FONT_HEADER  = Font(bold=True, size=11, color="FFFFFF")
FONT_LABEL   = Font(bold=True, size=11)
FONT_NOTE    = Font(italic=True, size=10, color=COLOR_LABEL)
FONT_CODE    = Font(name="Consolas", size=10)
FONT_LINK    = Font(underline="single", color=COLOR_LINK, size=11)
FONT_PK      = Font(bold=True, size=10, color="C00000")

COLOR_SENSITIVE = "FFE0E0"   # đỏ nhạt — highlight row nhạy cảm trong "Mục lục"

FILL_HEADER    = PatternFill("solid", fgColor=COLOR_HEADER_BG)
FILL_SECTION   = PatternFill("solid", fgColor=COLOR_SECTION)
FILL_ALT       = PatternFill("solid", fgColor=COLOR_ALT_ROW)
FILL_SENSITIVE = PatternFill("solid", fgColor=COLOR_SENSITIVE)

_THIN  = Side(border_style="thin", color="BFBFBF")
BORDER = Border(left=_THIN, right=_THIN, top=_THIN, bottom=_THIN)

ALIGN_HEADER = Alignment(horizontal="center", vertical="center", wrap_text=True)
ALIGN_CELL   = Alignment(horizontal="left",   vertical="center", wrap_text=True)
ALIGN_LABEL  = Alignment(horizontal="right",  vertical="center")


# ============================================================================
# EXCEL HELPERS
# ============================================================================
_FORBIDDEN_SHEET_CHARS = set(r"[]:*?/\\")


def safe_sheet_name(name: str, used: set[str]) -> str:
    """Excel sheet name: max 31 chars, không chứa [ ] : * ? / \\."""
    cleaned = "".join(c if c not in _FORBIDDEN_SHEET_CHARS else "_" for c in name)
    cleaned = cleaned[:31] or "Sheet"
    base = cleaned
    counter = 2
    while cleaned in used:
        suffix = f"_{counter}"
        cleaned = base[: 31 - len(suffix)] + suffix
        counter += 1
    used.add(cleaned)
    return cleaned


def write_table(
    ws: Worksheet,
    start_row: int,
    headers: list[str],
    rows: list[list[Any]],
    col_widths: list[int],
    bold_first_col_pk: bool = False,
) -> int:
    """Vẽ 1 table. Trả về row number của dòng trống ngay sau table."""
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=start_row, column=col_idx, value=header)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        cell.alignment = ALIGN_HEADER
        cell.border = BORDER
    ws.row_dimensions[start_row].height = 24

    for r, row in enumerate(rows, start=start_row + 1):
        is_alt = (r % 2 == 0)
        for c, value in enumerate(row, start=1):
            cell = ws.cell(row=r, column=c, value=value)
            cell.alignment = ALIGN_CELL
            cell.border = BORDER
            if is_alt:
                cell.fill = FILL_ALT
            if bold_first_col_pk and c == 1 and isinstance(value, str) and " (PK)" in value:
                cell.font = FONT_PK

    for i, w in enumerate(col_widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    return start_row + len(rows) + 2


def kv_section(ws: Worksheet, row: int, items: list[tuple[str, Any]]) -> int:
    """Viết khối label-value 2 cột (label fill xanh nhạt)."""
    for label, value in items:
        c1 = ws.cell(row=row, column=1, value=label)
        c1.font = FONT_LABEL
        c1.alignment = ALIGN_LABEL
        c1.fill = FILL_SECTION
        c1.border = BORDER

        c2 = ws.cell(row=row, column=2, value=value)
        c2.alignment = ALIGN_CELL
        c2.border = BORDER
        row += 1
    return row + 1


def write_code_block(ws: Worksheet, row: int, text: str, col_span: int) -> int:
    """Ghi 1 block code (JSON, curl...) merge nhiều cột."""
    cell = ws.cell(row=row, column=1, value=text)
    cell.font = FONT_CODE
    cell.fill = FILL_ALT
    cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
    cell.border = BORDER
    if col_span > 1:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=col_span)
    line_count = text.count("\n") + 1
    ws.row_dimensions[row].height = min(line_count * 15, 600)
    return row + 2


# ============================================================================
# BUILD: SHEET "MỤC LỤC"
# ============================================================================
def build_index_sheet(
    wb: WorkbookType,
    sheet_name: str,
    tables_info: list[dict[str, Any]],
) -> None:
    ws = wb.create_sheet(sheet_name)
    ws.sheet_view.showGridLines = False

    ws.cell(row=1, column=1, value="TÀI LIỆU API — DANH SÁCH ENDPOINT").font = FONT_TITLE
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=9)

    info_lines = [
        f"Database: {DB_NAME}    |    Schema: {DB_SCHEMA}    |    Host: {DB_HOST}:{DB_PORT}",
        f"Base URL: {API_BASE_URL}    |    Authentication: {'Required' if API_AUTH_REQUIRED else 'Public'}",
        f"Tổng số endpoint: {len(tables_info)}    |    Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
    ]
    for i, line in enumerate(info_lines, start=2):
        c = ws.cell(row=i, column=1, value=line)
        c.font = FONT_NOTE
        ws.merge_cells(start_row=i, start_column=1, end_row=i, end_column=9)

    ws.cell(row=6, column=1,
            value="Click vào tên sheet ở cột 'Sheet' để jump tới chi tiết endpoint. "
                  "Cột 'Table Temp' = Yes cho bảng tạm (auto theo 'temp_'/'tmp_' hoặc đánh dấu thủ công). "
                  "Cột 'Sensitive' = Yes cho bảng chứa thông tin nhạy cảm — row được highlight đỏ nhạt.").font = FONT_NOTE
    ws.merge_cells(start_row=6, start_column=1, end_row=6, end_column=9)

    # Header
    headers = ["STT", "Method", "Endpoint URL", "Table", "Table Temp", "Sensitive", "Sheet", "Mô tả", "Số cột"]
    widths   = [6,     10,       40,             28,      12,           12,          22,      50,      10]
    for col_idx, header in enumerate(headers, start=1):
        cell = ws.cell(row=8, column=col_idx, value=header)
        cell.font = FONT_HEADER
        cell.fill = FILL_HEADER
        cell.alignment = ALIGN_HEADER
        cell.border = BORDER
    ws.row_dimensions[8].height = 24
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w

    # Rows
    for idx, info in enumerate(tables_info, start=1):
        r = 8 + idx
        is_alt = (r % 2 == 0)

        sensitive = is_sensitive_table(info["table"])
        values = [
            idx,
            "GET",
            endpoint_for(info["table"]),
            info["table"],
            "Yes" if is_temp_table(info["table"]) else "",
            "Yes" if sensitive else "",
            info["sheet_name"],
            (info["table_comment"] or "").strip() or "(chưa có comment)",
            info["num_columns"],
        ]
        for c, v in enumerate(values, start=1):
            cell = ws.cell(row=r, column=c, value=v)
            cell.alignment = ALIGN_CELL
            cell.border = BORDER
            # Highlight đè ưu tiên: sensitive > zebra
            if sensitive:
                cell.fill = FILL_SENSITIVE
            elif is_alt:
                cell.fill = FILL_ALT

        # Hyperlink trên cột "Sheet" (cột 7 sau khi thêm "Table Temp" + "Sensitive")
        link_cell = ws.cell(row=r, column=7)
        link_cell.hyperlink = f"#'{info['sheet_name']}'!A1"
        link_cell.font = FONT_LINK

    ws.freeze_panes = "A9"
    ws.auto_filter.ref = f"A8:{get_column_letter(len(headers))}{8 + len(tables_info)}"


# ============================================================================
# BUILD: SHEET "QUY ƯỚC CHUNG"
# ============================================================================
def build_conventions_sheet(wb: WorkbookType, sheet_name: str) -> None:
    ws = wb.create_sheet(sheet_name)
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 55
    ws.column_dimensions["F"].width = 30

    ws.cell(row=1, column=1, value="QUY ƯỚC CHUNG CHO TẤT CẢ API").font = FONT_TITLE
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=6)

    ws.cell(row=2, column=1,
            value="Các quy ước dưới đây áp dụng cho mọi endpoint trong tài liệu này. "
                  "Tham số riêng của từng table xem ở sheet tương ứng.").font = FONT_NOTE
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=6)

    row = 4

    # ---- A. Base URL & Auth ----
    ws.cell(row=row, column=1, value="A. BASE URL & AUTHENTICATION").font = FONT_H2
    row = kv_section(ws, row + 1, [
        ("Base URL",         API_BASE_URL),
        ("Auth",             "Bearer Token (Authorization header)" if API_AUTH_REQUIRED else "Không bắt buộc"),
        ("Content-Type",     "application/json"),
        ("Rate Limit",       "100 requests/phút/IP (gợi ý)"),
    ])

    # ---- B. Pagination ----
    ws.cell(row=row, column=1, value="B. PHÂN TRANG (PAGINATION) — áp dụng cho mọi GET list").font = FONT_H2
    row = write_table(ws, row + 1,
        headers=["Tham số", "Kiểu", "Bắt buộc", "Mặc định", "Mô tả", "Ví dụ"],
        rows=[
            ["page",  "integer", "Không", "1",  "Số trang, bắt đầu từ 1.",            "?page=2"],
            ["limit", "integer", "Không", "20", "Số bản ghi mỗi trang (tối đa 100).", "?limit=50"],
        ],
        col_widths=[18, 14, 12, 14, 55, 30],
    )

    # ---- C. Sorting ----
    ws.cell(row=row, column=1, value="C. SẮP XẾP (SORTING)").font = FONT_H2
    row = write_table(ws, row + 1,
        headers=["Tham số", "Kiểu", "Bắt buộc", "Mặc định", "Mô tả", "Ví dụ"],
        rows=[
            ["sort",  "string", "Không", "id",  "Tên cột để sort (chỉ cột có index).", "?sort=created_at"],
            ["order", "string", "Không", "asc", "asc hoặc desc.",                       "?order=desc"],
        ],
        col_widths=[18, 14, 12, 14, 55, 30],
    )

    # ---- D. Field selection ----
    ws.cell(row=row, column=1, value="D. CHỌN FIELD (FIELD SELECTION)").font = FONT_H2
    row = write_table(ws, row + 1,
        headers=["Tham số", "Kiểu", "Bắt buộc", "Mặc định", "Mô tả", "Ví dụ"],
        rows=[
            ["fields", "string", "Không", "(tất cả)",
             "Danh sách cột muốn lấy, cách nhau dấu phẩy. Giúp giảm payload.",
             "?fields=id,name,created_at"],
        ],
        col_widths=[18, 14, 12, 14, 55, 30],
    )

    # ---- E. Response wrapper ----
    ws.cell(row=row, column=1, value="E. CẤU TRÚC RESPONSE 200").font = FONT_H2
    ws.cell(row=row + 1, column=1,
            value="Mọi list endpoint đều trả về JSON theo cấu trúc này. "
                  "Field bên trong data[] là các cột của table tương ứng — xem sheet riêng của từng table.").font = FONT_NOTE
    ws.merge_cells(start_row=row + 1, start_column=1, end_row=row + 1, end_column=6)

    sample_wrapper = {
        "data": [
            {"<column_1>": "...", "<column_2>": "...", "...": "..."}
        ],
        "meta": {
            "page": 1,
            "limit": 20,
            "total": 156,
            "total_pages": 8,
        },
        "links": {
            "self":  "/api/<resource>?page=1&limit=20",
            "first": "/api/<resource>?page=1&limit=20",
            "prev":  None,
            "next":  "/api/<resource>?page=2&limit=20",
            "last":  "/api/<resource>?page=8&limit=20",
        },
    }
    row = write_code_block(
        ws, row + 2,
        text=json.dumps(sample_wrapper, indent=2, ensure_ascii=False),
        col_span=6,
    )

    row = write_table(ws, row,
        headers=["Field", "Kiểu", "Mô tả"],
        rows=[
            ["data",            "array<object>",  "Danh sách bản ghi (cấu trúc theo từng table)."],
            ["meta.page",       "integer",        "Trang hiện tại."],
            ["meta.limit",      "integer",        "Số bản ghi/trang."],
            ["meta.total",      "integer",        "Tổng số bản ghi (sau filter)."],
            ["meta.total_pages","integer",        "Tổng số trang."],
            ["links.self",      "string",         "URL request hiện tại."],
            ["links.prev",      "string | null",  "URL trang trước (null nếu đang ở trang đầu)."],
            ["links.next",      "string | null",  "URL trang sau (null nếu đang ở trang cuối)."],
            ["links.first",     "string",         "URL trang đầu."],
            ["links.last",      "string",         "URL trang cuối."],
        ],
        col_widths=[24, 18, 80, 0, 0, 0][:3],
    )
    # Set rộng cho 3 cột đầu của bảng này
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 80

    # ---- F. HTTP Status & Error format ----
    ws.cell(row=row, column=1, value="F. HTTP STATUS CODES").font = FONT_H2
    row = write_table(ws, row + 1,
        headers=["Status", "Error Code", "Khi nào", "Cách xử lý"],
        rows=[
            ["200 OK",                    "—",                   "Request thành công.",                              "Đọc body."],
            ["400 Bad Request",           "VALIDATION_ERROR",    "Query param sai (vd: page=abc, limit > 100).",     "Sửa request rồi gửi lại."],
            ["401 Unauthorized",          "UNAUTHORIZED",        "Thiếu hoặc sai authentication token.",             "Đăng nhập lại."],
            ["403 Forbidden",             "FORBIDDEN",           "Không có quyền truy cập resource.",                "Liên hệ admin."],
            ["404 Not Found",             "RESOURCE_NOT_FOUND",  "Endpoint hoặc record không tồn tại.",              "Kiểm tra URL/ID."],
            ["429 Too Many Requests",     "RATE_LIMIT_EXCEEDED", "Vượt rate limit.",                                 "Retry sau N giây."],
            ["500 Internal Server Error", "INTERNAL_ERROR",      "Lỗi phía server.",                                 "Retry, báo team API nếu lặp lại."],
        ],
        col_widths=[22, 22, 50, 50],
    )

    ws.cell(row=row, column=1, value="G. CẤU TRÚC ERROR RESPONSE").font = FONT_H2
    err_example = {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "Tham số không hợp lệ.",
            "details": [
                {"field": "page",  "issue": "must be a positive integer"},
                {"field": "limit", "issue": "must be <= 100"},
            ],
        }
    }
    write_code_block(ws, row + 1, json.dumps(err_example, indent=2, ensure_ascii=False), col_span=6)


# ============================================================================
# BUILD: SHEET CHO 1 TABLE
# ============================================================================
def build_table_sheet(
    wb: WorkbookType,
    sheet_name: str,
    table: str,
    table_meta: dict[str, Any],
    columns: list[dict[str, Any]],
    sample_rows: list[dict[str, Any]],
) -> None:
    ws = wb.create_sheet(sheet_name)
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 22
    ws.column_dimensions["B"].width = 37   # 300 pixels — value column cho section A
    ws.column_dimensions["C"].width = 14
    ws.column_dimensions["D"].width = 18
    ws.column_dimensions["E"].width = 26
    ws.column_dimensions["F"].width = 45

    # Title
    ws.cell(row=1, column=1, value=f"GET {endpoint_for(table)}").font = FONT_TITLE
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=6)

    desc = (table_meta.get("table_comment") or f"Lấy danh sách bản ghi trong bảng {table}.").strip()
    cell = ws.cell(row=2, column=1, value=desc)
    cell.font = FONT_NOTE
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=6)

    # Quick link về mục lục
    back = ws.cell(row=3, column=1, value="<< Về mục lục")
    back.font = FONT_LINK
    back.hyperlink = "#'Mục lục'!A1"

    row = 5

    # ---- A. Thông tin endpoint ----
    ws.cell(row=row, column=1, value="A. THÔNG TIN ENDPOINT").font = FONT_H2
    row = kv_section(ws, row + 1, [
        ("HTTP Method",     "GET"),
        ("URL",             endpoint_for(table)),
        ("Table",           f"{DB_SCHEMA}.{table}"),
        ("Authentication",  "Required (Bearer Token)" if API_AUTH_REQUIRED else "Public"),
        ("Success",         "200 OK"),
        ("Số dòng (ước tính)", table_meta.get("estimated_rows") or 0),
    ])

    # ---- B. Input parameters ----
    ws.cell(row=row, column=1, value="B. THAM SỐ ĐẦU VÀO (Query Parameters)").font = FONT_H2
    ws.cell(row=row + 1, column=1,
            value="Theo chuẩn RESTful: TẤT CẢ params đều OPTIONAL. "
                  "Nếu không truyền bất kỳ param nào → API trả về TOÀN BỘ bản ghi (có phân trang). "
                  "Các param chung (page, limit, sort, order, fields) xem ở sheet 'Quy ước chung'.").font = FONT_NOTE
    ws.merge_cells(start_row=row + 1, start_column=1, end_row=row + 1, end_column=6)

    pk_columns = [c for c in columns if c["is_pk"]]
    input_rows: list[list[Any]] = []
    if pk_columns:
        for pk_col in pk_columns:
            pk_name = pk_col["column_name"]
            example_val = "1" if is_numeric_type(pk_col) else "abc"
            input_rows.append([
                pk_name,
                map_api_type(pk_col),
                "Không",
                "-",
                f"Lọc theo {pk_name} (Primary Key). Bỏ trống → trả về tất cả bản ghi.",
                f"{endpoint_for(table)}?{pk_name}={example_val}",
            ])
    else:
        input_rows.append([
            "(chưa có PK)", "-", "-", "-",
            "Table này không có Primary Key. Hãy tự bổ sung tham số filter phù hợp sau.",
            "-",
        ])

    row = write_table(ws, row + 2,
        headers=["Tham số", "Kiểu", "Bắt buộc", "Mặc định", "Mô tả", "Ví dụ"],
        rows=input_rows,
        col_widths=[18, 22, 12, 14, 50, 50],
    )

    # ---- C. Output schema ----
    ws.cell(row=row, column=1, value="C. KẾT QUẢ TRẢ VỀ — các field trong mỗi bản ghi của data[]").font = FONT_H2
    ws.cell(row=row + 1, column=1,
            value="Wrapper (data/meta/links) xem ở sheet 'Quy ước chung'. Bảng dưới là cấu trúc 1 phần tử trong data[].").font = FONT_NOTE
    ws.merge_cells(start_row=row + 1, start_column=1, end_row=row + 1, end_column=6)

    output_rows = []
    for c in columns:
        marks = []
        if c["is_pk"]:     marks.append("PK")
        if c["has_index"]: marks.append("indexed")
        output_rows.append([
            c["column_name"] + (" (PK)" if c["is_pk"] else ""),
            map_api_type(c),
            "Có" if c["is_nullable"] == "YES" else "Không",
            ", ".join(marks),
            c["column_default"] or "",
            (c["column_comment"] or "").strip(),
        ])

    row = write_table(ws, row + 2,
        headers=["Field", "Kiểu", "Nullable", "Đặc tính", "Default", "Mô tả"],
        rows=output_rows,
        col_widths=[28, 28, 12, 18, 26, 50],
        bold_first_col_pk=True,
    )

    # ---- D. Sample response (data thật) ----
    ws.cell(row=row, column=1, value="D. VÍ DỤ RESPONSE 200 (DATA THẬT TỪ DB)").font = FONT_H2

    if not sample_rows:
        ws.cell(row=row + 1, column=1,
                value="(Table trống — chưa có data thật để làm ví dụ. "
                      "Cấu trúc response vẫn theo wrapper ở sheet 'Quy ước chung'.)").font = FONT_NOTE
        ws.merge_cells(start_row=row + 1, start_column=1, end_row=row + 1, end_column=6)
        ws.column_dimensions["B"].width = 37
        return

    column_names = [c["column_name"] for c in columns]
    sample_data = [
        {name: to_json_sample(record.get(name)) for name in column_names}
        for record in sample_rows
    ]

    total = int(table_meta.get("estimated_rows") or len(sample_rows))
    limit = 20
    total_pages = max(1, (total + limit - 1) // limit) if total else 1

    sample_response = {
        "data": sample_data,
        "meta": {
            "page": 1,
            "limit": limit,
            "total": total,
            "total_pages": total_pages,
        },
        "links": {
            "self":  f"{endpoint_for(table)}?page=1&limit={limit}",
            "first": f"{endpoint_for(table)}?page=1&limit={limit}",
            "prev":  None,
            "next":  f"{endpoint_for(table)}?page=2&limit={limit}" if total_pages > 1 else None,
            "last":  f"{endpoint_for(table)}?page={total_pages}&limit={limit}",
        },
    }
    json_text = json.dumps(sample_response, indent=2, ensure_ascii=False, default=str)
    write_code_block(ws, row + 1, json_text, col_span=6)

    # Force column B = 37 (300 px) sau cùng, vì write_table() ở section B/C
    # đã set column_dimensions["B"] theo col_widths riêng của chúng.
    ws.column_dimensions["B"].width = 37


# ============================================================================
# MAIN
# ============================================================================
def resolve_tables_to_process() -> list[str]:
    """Quyết định danh sách table cần generate."""
    if TABLE_NAMES:
        print(f"  Using TABLE_NAMES from env: {len(TABLE_NAMES)} table(s)")
        tables = TABLE_NAMES
    else:
        print(f"  Auto-discovering tables in schema '{DB_SCHEMA}' ...")
        tables = fetch_all_tables()
        print(f"  Found {len(tables)} table(s)")

    if MAX_TABLES > 0 and len(tables) > MAX_TABLES:
        print(f"  Limiting to first {MAX_TABLES} table(s) (MAX_TABLES={MAX_TABLES})")
        tables = tables[:MAX_TABLES]

    return tables


def generate_documentation() -> Path:
    print(f"Connecting to {DB_HOST}:{DB_PORT}/{DB_NAME} ...")
    tables = resolve_tables_to_process()
    if not tables:
        raise SystemExit("[ERROR] Không có table nào để generate. Kiểm tra TABLE_NAMES hoặc DB_SCHEMA.")

    # Đọc metadata cho từng table
    table_data: list[dict[str, Any]] = []
    used_sheet_names: set[str] = set()
    # Reserve tên sheet "Mục lục" và "Quy ước chung" trước
    index_sheet_name = safe_sheet_name("Mục lục", used_sheet_names)
    conv_sheet_name  = safe_sheet_name("Quy ước chung", used_sheet_names)

    for table in tables:
        print(f"  - Reading metadata for '{table}' ...", end=" ")
        try:
            meta = fetch_table_meta(table)
            cols = fetch_columns(table)
        except psycopg2.Error as e:
            print(f"SKIP ({e})")
            continue
        if not cols:
            print("SKIP (table không tồn tại hoặc không có cột)")
            continue
        try:
            samples = fetch_sample_rows(table, limit=2)
        except psycopg2.Error as e:
            print(f"(warn: cannot fetch samples: {e}) ", end="")
            samples = []
        sheet_name = safe_sheet_name(table, used_sheet_names)
        table_data.append({
            "table": table,
            "sheet_name": sheet_name,
            "table_comment": meta.get("table_comment"),
            "estimated_rows": meta.get("estimated_rows", 0),
            "num_columns": len(cols),
            "columns": cols,
            "meta": meta,
            "samples": samples,
        })
        print(f"{len(cols)} columns, {len(samples)} sample rows -> sheet '{sheet_name}'")

    if not table_data:
        raise SystemExit("[ERROR] Không generate được table nào (tất cả đều skip).")

    # Build workbook
    print("Building Excel workbook ...")
    wb = Workbook()
    wb.remove(wb.active)
    build_index_sheet(wb, index_sheet_name, table_data)
    build_conventions_sheet(wb, conv_sheet_name)
    for info in table_data:
        build_table_sheet(
            wb,
            sheet_name=info["sheet_name"],
            table=info["table"],
            table_meta=info["meta"],
            columns=info["columns"],
            sample_rows=info["samples"],
        )
    wb.active = 0

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = OUTPUT_DIR / f"API_doc_{DB_NAME}_{timestamp}.xlsx"
    wb.save(output_path)

    print(f"[OK] Đã tạo tài liệu cho {len(table_data)} table(s): {output_path.resolve()}")
    return output_path


if __name__ == "__main__":
    try:
        generate_documentation()
    except psycopg2.OperationalError as e:
        print(f"[ERROR] Không kết nối được DB: {e}", file=sys.stderr)
        sys.exit(1)
    except psycopg2.Error as e:
        print(f"[ERROR] Database error: {e}", file=sys.stderr)
        sys.exit(1)
