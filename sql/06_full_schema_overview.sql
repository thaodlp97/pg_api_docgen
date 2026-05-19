-- =============================================================================
-- 06_full_schema_overview.sql
-- Mục đích: 1 query "all-in-one" cho mỗi table - đủ thông tin để design API
-- Output: mỗi dòng = 1 cột, kèm thông tin PK/FK/Index/Nullable/Comment
-- Cách dùng:
--   psql -U <user> -d nbk2020_it -f 06_full_schema_overview.sql
--
-- Gợi ý: nên export ra CSV để dễ làm tài liệu:
--   \copy (...query...) TO 'schema_overview.csv' CSV HEADER
-- =============================================================================

WITH pk_cols AS (
    -- Map column -> có phải PK không
    SELECT
        kcu.table_schema,
        kcu.table_name,
        kcu.column_name
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
        ON  tc.constraint_name = kcu.constraint_name
        AND tc.table_schema    = kcu.table_schema
    WHERE tc.constraint_type = 'PRIMARY KEY'
),
fk_cols AS (
    -- Map column -> FK đi tới đâu
    SELECT
        kcu.table_schema,
        kcu.table_name,
        kcu.column_name,
        ccu.table_schema AS ref_schema,
        ccu.table_name   AS ref_table,
        ccu.column_name  AS ref_column
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu
        ON  tc.constraint_name = kcu.constraint_name
        AND tc.table_schema    = kcu.table_schema
    JOIN information_schema.constraint_column_usage ccu
        ON  ccu.constraint_name = tc.constraint_name
        AND ccu.table_schema    = tc.table_schema
    WHERE tc.constraint_type = 'FOREIGN KEY'
),
indexed_cols AS (
    -- Map column -> có index không (cột đầu của bất kỳ index nào)
    SELECT DISTINCT
        n.nspname AS table_schema,
        t.relname AS table_name,
        a.attname AS column_name
    FROM pg_class t
    JOIN pg_namespace n ON n.oid = t.relnamespace
    JOIN pg_index ix    ON t.oid = ix.indrelid
    JOIN pg_attribute a ON a.attrelid = t.oid
                       AND a.attnum   = ANY(ix.indkey)
    WHERE t.relkind = 'r'
      AND n.nspname NOT IN ('pg_catalog', 'information_schema')
)
SELECT
    c.table_schema                                AS schema_name,
    c.table_name                                  AS table_name,
    c.ordinal_position                            AS pos,
    c.column_name                                 AS column_name,
    CASE
        WHEN c.data_type IN ('character varying', 'character')
             AND c.character_maximum_length IS NOT NULL
            THEN c.data_type || '(' || c.character_maximum_length || ')'
        WHEN c.data_type = 'numeric'
             AND c.numeric_precision IS NOT NULL
            THEN 'numeric(' || c.numeric_precision || ',' || COALESCE(c.numeric_scale, 0) || ')'
        ELSE c.data_type
    END                                           AS data_type,
    c.is_nullable                                 AS nullable,
    c.column_default                              AS default_value,
    CASE WHEN pk.column_name IS NOT NULL THEN 'YES' ELSE '' END AS is_pk,
    CASE
        WHEN fk.column_name IS NOT NULL
            THEN fk.ref_schema || '.' || fk.ref_table || '.' || fk.ref_column
        ELSE ''
    END                                           AS fk_ref,
    CASE WHEN idx.column_name IS NOT NULL THEN 'YES' ELSE '' END AS has_index,
    col_description(pgc.oid, c.ordinal_position::int) AS column_comment
FROM information_schema.columns c
JOIN pg_class pgc
    ON pgc.relname = c.table_name
JOIN pg_namespace ns
    ON  ns.oid    = pgc.relnamespace
    AND ns.nspname = c.table_schema
LEFT JOIN pk_cols pk
    ON  pk.table_schema = c.table_schema
    AND pk.table_name   = c.table_name
    AND pk.column_name  = c.column_name
LEFT JOIN fk_cols fk
    ON  fk.table_schema = c.table_schema
    AND fk.table_name   = c.table_name
    AND fk.column_name  = c.column_name
LEFT JOIN indexed_cols idx
    ON  idx.table_schema = c.table_schema
    AND idx.table_name   = c.table_name
    AND idx.column_name  = c.column_name
WHERE c.table_schema NOT IN ('pg_catalog', 'information_schema')
  AND c.table_schema NOT LIKE 'pg_toast%'
ORDER BY c.table_schema, c.table_name, c.ordinal_position;
