-- =============================================================================
-- 02_list_columns.sql
-- Mục đích: Liệt kê toàn bộ COLUMNS của từng table trong database "nbk2020_it"
-- Bao gồm: tên cột, kiểu dữ liệu, độ dài, nullable, default, comment, vị trí
-- Cách dùng:
--   psql -U <user> -d nbk2020_it -f 02_list_columns.sql
-- =============================================================================

-- 2.1. Danh sách FULL tất cả columns của tất cả tables
SELECT
    c.table_schema                                        AS schema_name,
    c.table_name                                          AS table_name,
    c.ordinal_position                                    AS col_position,
    c.column_name                                         AS column_name,
    c.data_type                                           AS data_type,
    -- Hiển thị type "đẹp" hơn (vd: varchar(255), numeric(10,2))
    CASE
        WHEN c.data_type IN ('character varying', 'character')
             AND c.character_maximum_length IS NOT NULL
            THEN c.data_type || '(' || c.character_maximum_length || ')'
        WHEN c.data_type = 'numeric'
             AND c.numeric_precision IS NOT NULL
            THEN 'numeric(' || c.numeric_precision || ',' || COALESCE(c.numeric_scale, 0) || ')'
        ELSE c.data_type
    END                                                   AS full_data_type,
    c.character_maximum_length                            AS max_length,
    c.numeric_precision                                   AS numeric_precision,
    c.numeric_scale                                       AS numeric_scale,
    c.is_nullable                                         AS is_nullable,
    c.column_default                                      AS column_default,
    col_description(pgc.oid, c.ordinal_position::int)     AS column_comment
FROM information_schema.columns c
JOIN pg_class pgc
    ON pgc.relname = c.table_name
JOIN pg_namespace n
    ON n.oid = pgc.relnamespace
   AND n.nspname = c.table_schema
WHERE c.table_schema NOT IN ('pg_catalog', 'information_schema')
  AND c.table_schema NOT LIKE 'pg_toast%'
  AND c.table_schema NOT LIKE 'pg_temp%'
ORDER BY c.table_schema, c.table_name, c.ordinal_position;


-- 2.2. Bảng tóm tắt: số lượng cột mỗi table
SELECT
    table_schema,
    table_name,
    COUNT(*) AS total_columns
FROM information_schema.columns
WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
GROUP BY table_schema, table_name
ORDER BY table_schema, table_name;


-- 2.3. (Tùy chọn) Lọc cột của 1 table cụ thể
-- Thay 'your_table_name' bằng tên table cần xem
/*
SELECT
    ordinal_position,
    column_name,
    data_type,
    character_maximum_length,
    is_nullable,
    column_default
FROM information_schema.columns
WHERE table_schema = 'public'
  AND table_name = 'your_table_name'
ORDER BY ordinal_position;
*/
