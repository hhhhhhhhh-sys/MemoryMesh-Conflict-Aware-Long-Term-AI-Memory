CREATE DATABASE IF NOT EXISTS memorymesh_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE memorymesh_db;

CREATE TABLE IF NOT EXISTS users (
  id CHAR(36) PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  email VARCHAR(255) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role VARCHAR(32) NOT NULL DEFAULT 'user',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS conversations (
  id CHAR(36) PRIMARY KEY,
  user_id CHAR(36) NOT NULL,
  title VARCHAR(255) NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_conversations_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS messages (
  id CHAR(36) PRIMARY KEY,
  conversation_id CHAR(36) NOT NULL,
  role VARCHAR(16) NOT NULL,
  content TEXT NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_messages_conversation FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memories (
  id CHAR(36) PRIMARY KEY,
  user_id CHAR(36) NOT NULL,
  information TEXT NOT NULL,
  category VARCHAR(64) NOT NULL,
  entity VARCHAR(255),
  subject VARCHAR(255),
  fact_value VARCHAR(1000),
  fact_context VARCHAR(255),
  source VARCHAR(128) NOT NULL DEFAULT 'chat',
  confidence DECIMAL(5,4) NOT NULL DEFAULT 0.8000,
  status VARCHAR(32) NOT NULL DEFAULT 'active',
  verification_status VARCHAR(32) NOT NULL DEFAULT 'unverified',
  original_statement TEXT,
  valid_from DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  valid_until DATETIME NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  INDEX idx_memories_user_status (user_id, status),
  INDEX idx_memories_category (category),
  INDEX idx_memories_validity (valid_from, valid_until),
  CONSTRAINT fk_memories_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memory_sources (
  id CHAR(36) PRIMARY KEY,
  memory_id CHAR(36) NOT NULL,
  source_type VARCHAR(64) NOT NULL,
  source_reference VARCHAR(255),
  original_statement TEXT,
  confidence DECIMAL(5,4) NOT NULL DEFAULT 0.8000,
  verification_status VARCHAR(32) NOT NULL DEFAULT 'unverified',
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_sources_memory FOREIGN KEY (memory_id) REFERENCES memories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memory_relationships (
  id CHAR(36) PRIMARY KEY,
  source_memory_id CHAR(36) NOT NULL,
  target_memory_id CHAR(36) NOT NULL,
  relationship_type VARCHAR(64) NOT NULL,
  label VARCHAR(128),
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_rel_source FOREIGN KEY (source_memory_id) REFERENCES memories(id) ON DELETE CASCADE,
  CONSTRAINT fk_rel_target FOREIGN KEY (target_memory_id) REFERENCES memories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memory_versions (
  id CHAR(36) PRIMARY KEY,
  memory_id CHAR(36) NOT NULL,
  information TEXT NOT NULL,
  status VARCHAR(32) NOT NULL,
  valid_from DATETIME NOT NULL,
  valid_until DATETIME NULL,
  reason TEXT,
  source VARCHAR(128),
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_versions_memory FOREIGN KEY (memory_id) REFERENCES memories(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS memory_conflicts (
  id CHAR(36) PRIMARY KEY,
  user_id CHAR(36) NOT NULL,
  memory_id CHAR(36) NOT NULL,
  new_memory_id CHAR(36) NULL,
  conflict_type VARCHAR(32) NOT NULL,
  status VARCHAR(32) NOT NULL DEFAULT 'pending',
  details TEXT,
  recommendation TEXT,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_conflicts_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
  CONSTRAINT fk_conflicts_memory FOREIGN KEY (memory_id) REFERENCES memories(id) ON DELETE CASCADE,
  CONSTRAINT fk_conflicts_new_memory FOREIGN KEY (new_memory_id) REFERENCES memories(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS conflict_resolutions (
  id CHAR(36) PRIMARY KEY,
  conflict_id CHAR(36) NOT NULL,
  user_id CHAR(36) NOT NULL,
  action VARCHAR(32) NOT NULL,
  notes TEXT,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_resolution_conflict FOREIGN KEY (conflict_id) REFERENCES memory_conflicts(id) ON DELETE CASCADE,
  CONSTRAINT fk_resolution_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS audit_logs (
  id CHAR(36) PRIMARY KEY,
  user_id CHAR(36) NULL,
  action VARCHAR(64) NOT NULL,
  entity_type VARCHAR(64) NOT NULL,
  entity_id CHAR(36),
  details TEXT,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS revoked_tokens (
  jti CHAR(36) PRIMARY KEY,
  expires_at DATETIME NOT NULL,
  created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  INDEX idx_revoked_tokens_expiry (expires_at)
);

CREATE TABLE IF NOT EXISTS user_preferences (
  user_id CHAR(36) PRIMARY KEY,
  confidence_threshold DECIMAL(5,4) NOT NULL DEFAULT 0.7000,
  retention_days INT NOT NULL DEFAULT 0,
  updated_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  CONSTRAINT fk_preferences_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
