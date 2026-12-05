from pydantic import BaseModel, EmailStr, Field, model_validator
from typing import Optional, Literal
from datetime import datetime


class RegisterRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: dict


class MemoryCreate(BaseModel):
    information: str = Field(min_length=1, max_length=10000)
    category: str = Field(default="General", min_length=1, max_length=64)
    confidence: float = Field(default=0.8, ge=0, le=1)
    source: str = Field(default="manual", min_length=1, max_length=128)
    valid_from: Optional[datetime] = None


class MemoryUpdate(BaseModel):
    information: Optional[str] = Field(default=None, min_length=1, max_length=10000)
    category: Optional[str] = Field(default=None, min_length=1, max_length=64)
    confidence: Optional[float] = Field(default=None, ge=0, le=1)
    status: Optional[Literal["active", "historical", "disputed", "archived", "context-dependent"]] = None
    valid_from: Optional[datetime] = None
    reason: Optional[str] = Field(default="Manual edit", max_length=1000)

    @model_validator(mode="after")
    def require_update(self):
        if not self.model_fields_set.intersection({"information", "category", "confidence", "status", "valid_from"}):
            raise ValueError("At least one memory field must be provided")
        return self


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)
    conversation_id: Optional[str] = None


class ConflictResolve(BaseModel):
    action: Literal["accept_new", "keep_context", "unresolved", "reject_new", "manual_review"]
    notes: Optional[str] = Field(default=None, max_length=2000)


class RelationshipCreate(BaseModel):
    source_memory_id: str
    target_memory_id: str
    relationship_type: str = Field(min_length=1, max_length=64)
    label: Optional[str] = Field(default=None, max_length=128)


class SettingsUpdate(BaseModel):
    confidence_threshold: float = Field(ge=0, le=1)
    retention_days: Optional[int] = Field(default=None, ge=0, le=36500)


class ProfileUpdate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
