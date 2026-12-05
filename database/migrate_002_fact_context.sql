USE memorymesh_db;
SET @has_fact_context = (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'memories'
    AND column_name = 'fact_context'
);
SET @migration_sql = IF(
  @has_fact_context = 0,
  'ALTER TABLE memories ADD COLUMN fact_context VARCHAR(255) NULL',
  'SELECT 1'
);
PREPARE migration_statement FROM @migration_sql;
EXECUTE migration_statement;
DEALLOCATE PREPARE migration_statement;
