-- =============================================================================
-- 01_list_tables.sql
-- Mục đích: Liệt kê toàn bộ tables trong database "nbk2020_it"
-- Bao gồm: schema, tên table, loại (table/view), số dòng ước tính, comment
-- Cách dùng: kết nối vào DB "nbk2020_it" rồi chạy file này
--   psql -U <user> -d nbk2020_it -f 01_list_tables.sql
-- =============================================================================

-- 1.1. Danh sách tất cả tables trong các schema do user tạo (loại trừ system schemas)
SELECT
    t.table_schema                                AS schema_name,
    t.table_name                                  AS table_name,
    t.table_type                                  AS table_type,         -- BASE TABLE / VIEW
    obj_description(c.oid, 'pg_class')            AS table_comment,
    c.reltuples::bigint                           AS estimated_row_count -- xấp xỉ, từ pg_class
FROM information_schema.tables t
JOIN pg_class c
    ON c.relname = t.table_name
JOIN pg_namespace n
    ON n.oid = c.relnamespace
   AND n.nspname = t.table_schema
WHERE t.table_schema NOT IN ('pg_catalog', 'information_schema')
  AND t.table_schema NOT LIKE 'pg_toast%'
  AND t.table_schema NOT LIKE 'pg_temp%'
ORDER BY t.table_schema, t.table_name;


-- 1.2. (Tùy chọn) Đếm số dòng CHÍNH XÁC cho từng table - chậm hơn nhưng đúng tuyệt đối
-- Bỏ comment block dưới nếu muốn dùng. Lưu ý: chạy lâu trên DB lớn.
/*
DO $$
DECLARE
    r record;
    cnt bigint;
BEGIN
    RAISE NOTICE '%-30s %-30s %s', 'schema', 'table', 'exact_row_count';
    FOR r IN
        SELECT table_schema, table_name
        FROM information_schema.tables
        WHERE table_type = 'BASE TABLE'
          AND table_schema NOT IN ('pg_catalog', 'information_schema')
        ORDER BY table_schema, table_name
    LOOP
        EXECUTE format('SELECT count(*) FROM %I.%I', r.table_schema, r.table_name) INTO cnt;
        RAISE NOTICE '%-30s %-30s %s', r.table_schema, r.table_name, cnt;
    END LOOP;
END $$;
*/


-- 1.3. Tổng số tables theo schema (thống kê nhanh)
SELECT
    table_schema,
    COUNT(*) FILTER (WHERE table_type = 'BASE TABLE') AS total_tables,
    COUNT(*) FILTER (WHERE table_type = 'VIEW')       AS total_views
FROM information_schema.tables
WHERE table_schema NOT IN ('pg_catalog', 'information_schema')
GROUP BY table_schema
ORDER BY table_schema;
