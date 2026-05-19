-- =============================================================================
-- 03_list_primary_keys.sql
-- Mục đích: Liệt kê PRIMARY KEY của tất cả tables
-- Quan trọng: PK là cột để build endpoint chi tiết, vd: GET /api/users/{id}
-- Cách dùng:
--   psql -U <user> -d nbk2020_it -f 03_list_primary_keys.sql
-- =============================================================================

-- 3.1. Primary keys của tất cả tables (gom các cột PK thành 1 dòng / table)
SELECT
    tc.table_schema                                       AS schema_name,
    tc.table_name                                         AS table_name,
    tc.constraint_name                                    AS pk_name,
    string_agg(kcu.column_name, ', '
               ORDER BY kcu.ordinal_position)             AS pk_columns
FROM information_schema.table_constraints tc
JOIN information_schema.key_column_usage kcu
    ON  tc.constraint_name = kcu.constraint_name
    AND tc.table_schema    = kcu.table_schema
    AND tc.table_name      = kcu.table_name
WHERE tc.constraint_type = 'PRIMARY KEY'
  AND tc.table_schema NOT IN ('pg_catalog', 'information_schema')
GROUP BY tc.table_schema, tc.table_name, tc.constraint_name
ORDER BY tc.table_schema, tc.table_name;


-- 3.2. Cảnh báo: các table KHÔNG có primary key (cần xem xét lại trước khi expose API)
SELECT
    t.table_schema,
    t.table_name
FROM information_schema.tables t
LEFT JOIN information_schema.table_constraints tc
    ON  tc.table_schema    = t.table_schema
    AND tc.table_name      = t.table_name
    AND tc.constraint_type = 'PRIMARY KEY'
WHERE t.table_type = 'BASE TABLE'
  AND t.table_schema NOT IN ('pg_catalog', 'information_schema')
  AND tc.constraint_name IS NULL
ORDER BY t.table_schema, t.table_name;
