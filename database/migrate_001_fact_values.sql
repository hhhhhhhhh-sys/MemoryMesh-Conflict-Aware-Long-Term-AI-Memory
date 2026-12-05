USE memorymesh_db;
SET @has_fact_value = (
  SELECT COUNT(*) FROM information_schema.columns
  WHERE table_schema = DATABASE()
    AND table_name = 'memories'
    AND column_name = 'fact_value'
);
SET @migration_sql = IF(
  @has_fact_value = 0,
  'ALTER TABLE memories ADD COLUMN fact_value VARCHAR(1000) NULL',
  'SELECT 1'
);
PREPARE migration_statement FROM @migration_sql;
EXECUTE migration_statement;
DEALLOCATE PREPARE migration_statement;
