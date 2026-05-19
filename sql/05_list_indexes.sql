-- =============================================================================
-- 05_list_indexes.sql
-- Mục đích: Liệt kê INDEXES của các tables
-- Quan trọng: cột nào có index -> nên cho phép filter/sort qua API param;
--             cột không có index -> cẩn thận khi cho filter (chậm).
-- Cách dùng:
--   psql -U <user> -d nbk2020_it -f 05_list_indexes.sql
-- =============================================================================

-- 5.1. Toàn bộ index: tên, table, cột, kiểu index, unique?, là PK?
SELECT
    n.nspname                                     AS schema_name,
    t.relname                                     AS table_name,
    i.relname                                     AS index_name,
    am.amname                                     AS index_type,        -- btree / gin / gist / hash...
    ix.indisunique                                AS is_unique,
    ix.indisprimary                               AS is_primary_key,
    array_to_string(
        ARRAY(
            SELECT pg_get_indexdef(ix.indexrelid, k + 1, true)
            FROM generate_subscripts(ix.indkey, 1) AS k
            ORDER BY k
        ),
        ', '
    )                                             AS index_columns
FROM pg_class t
JOIN pg_namespace n  ON n.oid  = t.relnamespace
JOIN pg_index ix     ON t.oid  = ix.indrelid
JOIN pg_class i      ON i.oid  = ix.indexrelid
JOIN pg_am am        ON am.oid = i.relam
WHERE t.relkind = 'r'  -- chỉ ordinary tables
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
  AND n.nspname NOT LIKE 'pg_toast%'
ORDER BY n.nspname, t.relname, i.relname;


-- 5.2. Tóm tắt: số lượng index mỗi table
SELECT
    n.nspname  AS schema_name,
    t.relname  AS table_name,
    COUNT(*)   AS total_indexes
FROM pg_class t
JOIN pg_namespace n ON n.oid = t.relnamespace
JOIN pg_index ix    ON t.oid = ix.indrelid
WHERE t.relkind = 'r'
  AND n.nspname NOT IN ('pg_catalog', 'information_schema')
GROUP BY n.nspname, t.relname
ORDER BY n.nspname, t.relname;
