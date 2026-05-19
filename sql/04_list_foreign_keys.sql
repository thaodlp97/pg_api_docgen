-- =============================================================================
-- 04_list_foreign_keys.sql
-- Mục đích: Liệt kê FOREIGN KEY giữa các tables
-- Quan trọng: FK cho biết quan hệ giữa các tables -> giúp design endpoint kiểu:
--   GET /api/users/{id}/orders   (vì orders.user_id FK -> users.id)
-- Cách dùng:
--   psql -U <user> -d nbk2020_it -f 04_list_foreign_keys.sql
-- =============================================================================

-- 4.1. Toàn bộ foreign keys, hiển thị cột nguồn -> cột đích
SELECT
    tc.table_schema                AS from_schema,
    tc.table_name                  AS from_table,
    kcu.column_name                AS from_column,
    ccu.table_schema               AS to_schema,
    ccu.table_name                 AS to_table,
    ccu.column_name                AS to_column,
    tc.constraint_name             AS fk_name,
    rc.update_rule                 AS on_update,
    rc.delete_rule                 AS on_delete
FROM information_schema.table_constraints AS tc
JOIN information_schema.key_column_usage AS kcu
    ON  tc.constraint_name = kcu.constraint_name
    AND tc.table_schema    = kcu.table_schema
JOIN information_schema.constraint_column_usage AS ccu
    ON  ccu.constraint_name = tc.constraint_name
    AND ccu.table_schema    = tc.table_schema
JOIN information_schema.referential_constraints AS rc
    ON  rc.constraint_name = tc.constraint_name
    AND rc.constraint_schema = tc.table_schema
WHERE tc.constraint_type = 'FOREIGN KEY'
  AND tc.table_schema NOT IN ('pg_catalog', 'information_schema')
ORDER BY tc.table_schema, tc.table_name, kcu.ordinal_position;


-- 4.2. Tóm tắt: mỗi table có bao nhiêu FK đi ra (outgoing) và bao nhiêu FK đi vào (incoming)
WITH out_fk AS (
    SELECT tc.table_schema, tc.table_name, COUNT(*) AS outgoing_fk
    FROM information_schema.table_constraints tc
    WHERE tc.constraint_type = 'FOREIGN KEY'
      AND tc.table_schema NOT IN ('pg_catalog', 'information_schema')
    GROUP BY tc.table_schema, tc.table_name
),
in_fk AS (
    SELECT ccu.table_schema, ccu.table_name, COUNT(*) AS incoming_fk
    FROM information_schema.table_constraints tc
    JOIN information_schema.constraint_column_usage ccu
        ON ccu.constraint_name = tc.constraint_name
       AND ccu.table_schema    = tc.table_schema
    WHERE tc.constraint_type = 'FOREIGN KEY'
      AND ccu.table_schema NOT IN ('pg_catalog', 'information_schema')
    GROUP BY ccu.table_schema, ccu.table_name
)
SELECT
    COALESCE(o.table_schema, i.table_schema) AS schema_name,
    COALESCE(o.table_name, i.table_name)     AS table_name,
    COALESCE(o.outgoing_fk, 0)               AS outgoing_fk,
    COALESCE(i.incoming_fk, 0)               AS incoming_fk
FROM out_fk o
FULL OUTER JOIN in_fk i
    ON o.table_schema = i.table_schema
   AND o.table_name   = i.table_name
ORDER BY schema_name, table_name;
