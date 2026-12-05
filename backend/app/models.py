from sqlalchemy import Column, String, Text, DateTime, DECIMAL, ForeignKey, Integer, Float
from sqlalchemy.sql import func
from .database import Base


class User(Base):
    __tablename__ = "users"
    id = Column(String(36), primary_key=True)
    name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(32), nullable=False, default="user")
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Conversation(Base):
    __tablename__ = "conversations"
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    title = Column(String(255), nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class Message(Base):
    __tablename__ = "messages"
    id = Column(String(36), primary_key=True)
    conversation_id = Column(String(36), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False)
    role = Column(String(16), nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class Memory(Base):
    __tablename__ = "memories"
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    information = Column(Text, nullable=False)
    category = Column(String(64), nullable=False)
    entity = Column(String(255))
    subject = Column(String(255))
    fact_value = Column(String(1000))
    fact_context = Column(String(255))
    source = Column(String(128), nullable=False, default="chat")
    confidence = Column(DECIMAL(5, 4), nullable=False, default=0.8)
    status = Column(String(32), nullable=False, default="active")
    verification_status = Column(String(32), nullable=False, default="unverified")
    original_statement = Column(Text)
    valid_from = Column(DateTime, nullable=False, server_default=func.now())
    valid_until = Column(DateTime)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class MemorySource(Base):
    __tablename__ = "memory_sources"
    id = Column(String(36), primary_key=True)
    memory_id = Column(String(36), ForeignKey("memories.id", ondelete="CASCADE"), nullable=False)
    source_type = Column(String(64), nullable=False)
    source_reference = Column(String(255))
    original_statement = Column(Text)
    confidence = Column(DECIMAL(5, 4), nullable=False, default=0.8)
    verification_status = Column(String(32), nullable=False, default="unverified")
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class MemoryRelationship(Base):
    __tablename__ = "memory_relationships"
    id = Column(String(36), primary_key=True)
    source_memory_id = Column(String(36), ForeignKey("memories.id", ondelete="CASCADE"), nullable=False)
    target_memory_id = Column(String(36), ForeignKey("memories.id", ondelete="CASCADE"), nullable=False)
    relationship_type = Column(String(64), nullable=False)
    label = Column(String(128))
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class MemoryVersion(Base):
    __tablename__ = "memory_versions"
    id = Column(String(36), primary_key=True)
    memory_id = Column(String(36), ForeignKey("memories.id", ondelete="CASCADE"), nullable=False)
    information = Column(Text, nullable=False)
    status = Column(String(32), nullable=False)
    valid_from = Column(DateTime, nullable=False)
    valid_until = Column(DateTime)
    reason = Column(Text)
    source = Column(String(128))
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class MemoryConflict(Base):
    __tablename__ = "memory_conflicts"
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    memory_id = Column(String(36), ForeignKey("memories.id", ondelete="CASCADE"), nullable=False)
    new_memory_id = Column(String(36), ForeignKey("memories.id", ondelete="SET NULL"))
    conflict_type = Column(String(32), nullable=False)
    status = Column(String(32), nullable=False, default="pending")
    details = Column(Text)
    recommendation = Column(Text)
    created_at = Column(DateTime, nullable=False, server_default=func.now())
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())


class ConflictResolution(Base):
    __tablename__ = "conflict_resolutions"
    id = Column(String(36), primary_key=True)
    conflict_id = Column(String(36), ForeignKey("memory_conflicts.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    action = Column(String(32), nullable=False)
    notes = Column(Text)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id = Column(String(36), primary_key=True)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"))
    action = Column(String(64), nullable=False)
    entity_type = Column(String(64), nullable=False)
    entity_id = Column(String(36))
    details = Column(Text)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class RevokedToken(Base):
    __tablename__ = "revoked_tokens"
    jti = Column(String(36), primary_key=True)
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, nullable=False, server_default=func.now())


class UserPreference(Base):
    __tablename__ = "user_preferences"
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    confidence_threshold = Column(Float, nullable=False, default=0.7)
    retention_days = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())
