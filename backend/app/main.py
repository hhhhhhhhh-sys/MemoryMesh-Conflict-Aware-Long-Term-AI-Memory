import os
import uuid
import hashlib
import hmac
import re
from collections import defaultdict, deque
from threading import Lock
from time import monotonic
from dotenv import load_dotenv
from pathlib import Path
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import FastAPI, Depends, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from sqlalchemy import or_, func, text
from jose import jwt, JWTError
from starlette.responses import JSONResponse

from .database import get_db
from .models import (
    User, Conversation, Message, Memory, MemorySource, MemoryRelationship,
    MemoryVersion, MemoryConflict, ConflictResolution, AuditLog,
    RevokedToken, UserPreference
)
from .schemas import (
    RegisterRequest, LoginRequest, TokenResponse, MemoryCreate, MemoryUpdate,
    ChatRequest, ConflictResolve, RelationshipCreate, SettingsUpdate, ProfileUpdate
)
from .services.ai_service import (
    AIServiceError, assess_conflict, extract_facts, grounded_answer,
    is_configured, validate_connection,
)
from .services.memory_engine import Fact, rule_extract

load_dotenv(Path(__file__).resolve().parents[1] / ".env")

SECRET = os.getenv("JWT_SECRET")
if not SECRET or len(SECRET) < 32 or SECRET == "replace-with-a-long-random-secret":
    raise RuntimeError("Set JWT_SECRET to a random value of at least 32 characters.")
ALGORITHM = "HS256"
security = HTTPBearer()

app = FastAPI(title="MemoryMesh AI API", version="1.0.0")
AUTH_RATE_WINDOW_SECONDS = 300
AUTH_RATE_LIMIT = 30
_auth_attempts = defaultdict(deque)
_auth_attempts_lock = Lock()
AI_REQUEST_WINDOW_SECONDS = 3600
AI_REQUEST_LIMIT = 99
_ai_request_attempts = defaultdict(deque)
_ai_request_attempts_lock = Lock()
allowed_origins = [
    origin.strip() for origin in os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",") if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def limit_auth_attempts(request: Request, call_next):
    if request.url.path not in {"/api/auth/login", "/api/auth/register"}:
        return await call_next(request)
    client_ip = request.client.host if request.client else "unknown"
    now = monotonic()
    with _auth_attempts_lock:
        attempts = _auth_attempts[client_ip]
        while attempts and now - attempts[0] >= AUTH_RATE_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= AUTH_RATE_LIMIT:
            retry_after = max(1, int(AUTH_RATE_WINDOW_SECONDS - (now - attempts[0])))
            return JSONResponse(
                status_code=429,
                content={"detail": "Too many authentication attempts. Try again later."},
                headers={"Retry-After": str(retry_after)},
            )
        attempts.append(now)
    return await call_next(request)


def hash_password(password: str) -> str:
    salt = os.urandom(16).hex()
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120000).hex()
    return f"pbkdf2_sha256${salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        _, salt, digest = encoded.split("$", 2)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120000).hex()
        return hmac.compare_digest(digest, candidate)
    except ValueError:
        return False


def create_token(user_id: str) -> str:
    payload = {"sub": user_id, "jti": str(uuid.uuid4()),
               "exp": datetime.now(timezone.utc) + timedelta(days=7)}
    return jwt.encode(payload, SECRET, algorithm=ALGORITHM)


def current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: Session = Depends(get_db),
) -> User:
    try:
        payload = jwt.decode(credentials.credentials, SECRET, algorithms=[ALGORITHM])
        user_id = payload.get("sub")
        token_id = payload.get("jti")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    if not token_id or db.query(RevokedToken).filter(RevokedToken.jti == token_id).first():
        raise HTTPException(status_code=401, detail="Invalid or revoked token")
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    return user


def ai_request_user(user: User = Depends(current_user)) -> User:
    if not is_configured():
        return user

    now = monotonic()
    with _ai_request_attempts_lock:
        attempts = _ai_request_attempts[user.id]
        while attempts and now - attempts[0] >= AI_REQUEST_WINDOW_SECONDS:
            attempts.popleft()
        if len(attempts) >= AI_REQUEST_LIMIT:
            retry_after = max(1, int(AI_REQUEST_WINDOW_SECONDS - (now - attempts[0])))
            raise HTTPException(
                status_code=429,
                detail=f"AI request limit exceeded ({AI_REQUEST_LIMIT} per hour). Try again later.",
                headers={"Retry-After": str(retry_after)},
            )
        attempts.append(now)
    return user


def memory_json(memory: Memory):
    return {
        "id": memory.id,
        "information": memory.information,
        "category": memory.category,
        "entity": memory.entity,
        "subject": memory.subject,
        "value": memory.fact_value,
        "context": memory.fact_context,
        "source": memory.source,
        "confidence": float(memory.confidence or 0),
        "status": memory.status,
        "verification_status": memory.verification_status,
        "original_statement": memory.original_statement,
        "valid_from": memory.valid_from.isoformat() if memory.valid_from else None,
        "valid_until": memory.valid_until.isoformat() if memory.valid_until else None,
        "created_at": memory.created_at.isoformat() if memory.created_at else None,
        "updated_at": memory.updated_at.isoformat() if memory.updated_at else None,
    }


def normalize_datetime(value: Optional[datetime]) -> Optional[datetime]:
    if value is not None and value.tzinfo is not None:
        return value.astimezone(timezone.utc).replace(tzinfo=None)
    return value


def audit(db: Session, user_id: Optional[str], action: str, entity_type: str, entity_id: str, details: str):
    db.add(AuditLog(id=str(uuid.uuid4()), user_id=user_id, action=action,
                    entity_type=entity_type, entity_id=entity_id, details=details))


@app.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected"}


@app.post("/api/auth/register")
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be empty")
    if db.query(User).filter(User.email == str(payload.email).lower()).first():
        raise HTTPException(status_code=409, detail="Email already registered")
    if len(payload.password) < 8:
        raise HTTPException(status_code=422, detail="Password must be at least 8 characters")
    user = User(id=str(uuid.uuid4()), name=name, email=str(payload.email).lower(),
                password_hash=hash_password(payload.password))
    db.add(user)
    db.flush()
    db.add(UserPreference(user_id=user.id))
    audit(db, user.id, "register", "user", user.id, "User registered")
    db.commit()
    db.refresh(user)
    return {"access_token": create_token(user.id), "token_type": "bearer",
            "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}}


@app.post("/api/auth/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == str(payload.email).lower()).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    audit(db, user.id, "login", "user", user.id, "User logged in")
    db.commit()
    return {"access_token": create_token(user.id), "token_type": "bearer",
            "user": {"id": user.id, "name": user.name, "email": user.email, "role": user.role}}


@app.post("/api/auth/logout")
def logout(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
):
    payload = jwt.decode(credentials.credentials, SECRET, algorithms=[ALGORITHM])
    expires_at = datetime.fromtimestamp(payload["exp"], timezone.utc).replace(tzinfo=None)
    db.add(RevokedToken(jti=payload["jti"], expires_at=expires_at))
    audit(db, user.id, "logout", "user", user.id, "User logged out")
    db.commit()
    return {"status": "logged_out"}


@app.get("/api/auth/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


@app.put("/api/auth/me")
def update_profile(payload: ProfileUpdate, db: Session = Depends(get_db),
                   user: User = Depends(current_user)):
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Name cannot be empty")
    email = str(payload.email).lower()
    existing = db.query(User).filter(User.email == email, User.id != user.id).first()
    if existing:
        raise HTTPException(status_code=409, detail="Email already registered")
    user.name = name
    user.email = email
    audit(db, user.id, "update_profile", "user", user.id, "Profile updated")
    db.commit()
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), user: User = Depends(current_user)):
    base = db.query(Memory).filter(Memory.user_id == user.id)
    total = base.count()
    active = base.filter(Memory.status == "active").count()
    historical = base.filter(Memory.status == "historical").count()
    disputed = base.filter(Memory.status == "disputed").count()
    conflicts = db.query(MemoryConflict).filter(MemoryConflict.user_id == user.id)
    pending = conflicts.filter(MemoryConflict.status == "pending").count()
    categories = db.query(Memory.category, func.count(Memory.id)).filter(Memory.user_id == user.id).group_by(Memory.category).all()
    recent = base.order_by(Memory.updated_at.desc()).limit(6).all()
    recent_conflicts = conflicts.order_by(MemoryConflict.created_at.desc()).limit(6).all()
    activity = db.query(func.date(Memory.created_at), func.count(Memory.id)).filter(
        Memory.user_id == user.id
    ).group_by(func.date(Memory.created_at)).order_by(func.date(Memory.created_at).desc()).limit(30).all()
    activity.reverse()
    updated = db.query(func.count(func.distinct(MemoryVersion.memory_id))).join(
        Memory, Memory.id == MemoryVersion.memory_id
    ).filter(Memory.user_id == user.id).scalar() or 0
    recent_activity = db.query(AuditLog).filter(AuditLog.user_id == user.id).order_by(
        AuditLog.created_at.desc()
    ).limit(8).all()
    return {
        "stats": {"total": total, "active": active, "historical": historical,
                  "conflicts": conflicts.count(), "pending": pending, "disputed": disputed,
                  "updated": updated},
        "category_distribution": [{"name": c or "General", "value": n} for c, n in categories],
        "activity": [{"date": str(d), "count": n} for d, n in activity],
        "recent_memories": [memory_json(m) for m in recent],
        "recent_conflicts": [{
            "id": c.id, "type": c.conflict_type, "status": c.status,
            "details": c.details, "created_at": c.created_at.isoformat(),
            "recommendation": c.recommendation,
        } for c in recent_conflicts],
        "recent_activity": [{
            "id": item.id, "action": item.action, "entity_type": item.entity_type,
            "details": item.details, "created_at": item.created_at.isoformat(),
        } for item in recent_activity],
    }


@app.get("/api/memories")
def memories(search: Optional[str] = None, category: Optional[str] = None,
             status: Optional[str] = None, db: Session = Depends(get_db),
             user: User = Depends(current_user)):
    query = db.query(Memory).filter(Memory.user_id == user.id)
    if search:
        query = query.filter(Memory.information.ilike(f"%{search}%"))
    if category:
        query = query.filter(Memory.category == category)
    if status:
        query = query.filter(Memory.status == status)
    return [memory_json(m) for m in query.order_by(Memory.updated_at.desc()).all()]


def _fact_for_memory(memory: Memory) -> Fact:
    extracted = rule_extract(memory.information)
    parsed = extracted[0]
    has_structured_fact = memory.fact_value is not None and memory.subject is not None
    return Fact(
        information=memory.information,
        category=memory.category,
        entity=(memory.entity if has_structured_fact else parsed.entity).casefold(),
        predicate=(memory.subject if has_structured_fact else parsed.predicate).casefold(),
        value=(memory.fact_value if has_structured_fact else parsed.value).casefold(),
        context=(memory.fact_context if has_structured_fact else parsed.context).casefold(),
    )


def store_fact(
    db: Session,
    user: User,
    fact: Fact,
    source: str,
    original_statement: str,
    confidence: float,
    valid_from: Optional[datetime] = None,
    source_reference: Optional[str] = None,
):
    duplicate = db.query(Memory).filter(
        Memory.user_id == user.id,
        Memory.status.in_(["active", "disputed", "context-dependent"]),
        func.lower(Memory.information) == fact.information.casefold(),
    ).first()
    if duplicate:
        db.add(MemorySource(
            id=str(uuid.uuid4()), memory_id=duplicate.id, source_type=source,
            source_reference=source_reference, original_statement=original_statement,
            confidence=confidence, verification_status="unverified",
        ))
        return "duplicate", duplicate, None

    memory = Memory(
        id=str(uuid.uuid4()), user_id=user.id, information=fact.information,
        category=fact.category, entity=fact.entity[:255], subject=fact.predicate[:255],
        fact_value=fact.value[:1000],
        fact_context=fact.context[:255],
        source=source, confidence=confidence, status="active",
        verification_status="unverified", original_statement=original_statement,
        valid_from=normalize_datetime(valid_from) or datetime.now(),
    )
    db.add(memory)
    db.flush()

    classification = "new"
    conflict_id = None
    related_memories = []
    conflict_memory = None
    pair_classification = None
    conflict_rationale = ""
    conflict_recommendation = ""
    active_memories = db.query(Memory).filter(
        Memory.user_id == user.id, Memory.status == "active", Memory.id != memory.id,
    ).all()
    for existing in active_memories:
        existing_fact = _fact_for_memory(existing)
        if existing_fact.entity != fact.entity and existing.category != fact.category:
            continue
        assessment_data = {
            "information": existing.information,
            "category": existing.category,
            "entity": existing_fact.entity,
            "predicate": existing_fact.predicate,
            "value": existing_fact.value,
            "context": existing_fact.context,
            "source": existing.source,
            "confidence": float(existing.confidence or 0),
            "valid_from": existing.valid_from.isoformat() if existing.valid_from else None,
            "valid_until": existing.valid_until.isoformat() if existing.valid_until else None,
            "verification_status": existing.verification_status,
        }
        try:
            pair_classification, rationale, recommendation = assess_conflict(assessment_data, fact)
        except AIServiceError:
            db.rollback()
            raise
        if pair_classification == "duplicate":
            db.delete(memory)
            db.add(MemorySource(
                id=str(uuid.uuid4()), memory_id=existing.id, source_type=source,
                source_reference=source_reference, original_statement=original_statement,
                confidence=confidence, verification_status="unverified",
            ))
            return "duplicate", existing, None
        if pair_classification in (None, "unrelated"):
            if existing.entity and existing.entity.casefold() == fact.entity.casefold():
                related_memories.append(existing)
            continue
        if pair_classification:
            classification = "conflict"
            memory.status = "disputed"
            conflict_memory = existing
            conflict_rationale = rationale
            conflict_recommendation = recommendation
            conflict = MemoryConflict(
                id=str(uuid.uuid4()), user_id=user.id, memory_id=existing.id,
                new_memory_id=memory.id, conflict_type=pair_classification,
                status="pending",
                details=f"{pair_classification.title()}: {rationale} Existing: '{existing.information}'. New: '{fact.information}'.",
                recommendation=recommendation,
            )
            db.add(conflict)
            conflict_id = conflict.id
            db.flush()
            break
        if existing.entity and existing.entity.casefold() == fact.entity.casefold():
            related_memories.append(existing)

    db.add(MemorySource(
        id=str(uuid.uuid4()), memory_id=memory.id, source_type=source,
        source_reference=source_reference, original_statement=original_statement,
        confidence=confidence, verification_status="unverified",
    ))
    if classification == "conflict":
        db.add(MemoryRelationship(
            id=str(uuid.uuid4()), source_memory_id=conflict_memory.id,
            target_memory_id=memory.id, relationship_type=pair_classification,
            label=pair_classification.replace("_", " ").title(),
        ))
    else:
        for related_memory in related_memories:
            db.add(MemoryRelationship(
                id=str(uuid.uuid4()), source_memory_id=related_memory.id,
                target_memory_id=memory.id, relationship_type="related",
                label="Related memory",
            ))

    return classification, memory, conflict_id


@app.post("/api/memories")
def create_memory(payload: MemoryCreate, db: Session = Depends(get_db),
                  user: User = Depends(ai_request_user)):
    text = payload.information.strip()
    if not text:
        raise HTTPException(status_code=422, detail="Information cannot be empty")
    try:
        facts = extract_facts(text)
    except AIServiceError as error:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(error)) from error
    if payload.category != "General":
        facts = [Fact(f.information, payload.category, f.entity, f.predicate, f.value, f.context) for f in facts]
    if not facts:
        raise HTTPException(status_code=422, detail="No facts could be extracted from this information")
    try:
        results = [
            store_fact(db, user, fact, payload.source, text, payload.confidence, payload.valid_from, "manual-entry")
            for fact in facts
        ]
    except AIServiceError as error:
        db.rollback()
        raise HTTPException(status_code=502, detail=str(error)) from error
    for classification, memory, _ in results:
        audit(db, user.id, "create_memory" if classification != "duplicate" else "duplicate_memory",
              "memory", memory.id, text)
    db.commit()
    memories_created = [memory_json(result[1]) for result in results]
    classifications = [result[0] for result in results]
    response = {
        "classification": "duplicate" if all(c == "duplicate" for c in classifications)
        else "conflict" if "conflict" in classifications else "new",
        "memory": memories_created[0],
        "memories": memories_created,
        "conflict_id": next((result[2] for result in results if result[2]), None),
    }
    return response


@app.get("/api/memories/{memory_id}")
def get_memory(memory_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    memory = db.query(Memory).filter(Memory.id == memory_id, Memory.user_id == user.id).first()
    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")
    sources = db.query(MemorySource).filter(MemorySource.memory_id == memory_id).all()
    versions = db.query(MemoryVersion).filter(MemoryVersion.memory_id == memory_id).order_by(MemoryVersion.created_at.desc()).all()
    relationships = db.query(MemoryRelationship).filter(
        or_(MemoryRelationship.source_memory_id == memory_id, MemoryRelationship.target_memory_id == memory_id)
    ).all()
    connected_ids = {
        relation.target_memory_id if relation.source_memory_id == memory_id else relation.source_memory_id
        for relation in relationships
    }
    connected = db.query(Memory).filter(Memory.user_id == user.id, Memory.id.in_(connected_ids)).all() if connected_ids else []
    return {"memory": memory_json(memory),
            "sources": [{"id": s.id, "source_type": s.source_type, "source_reference": s.source_reference,
                         "original_statement": s.original_statement, "confidence": float(s.confidence),
                         "verification_status": s.verification_status,
                         "created_at": s.created_at.isoformat()} for s in sources],
            "versions": [{"id": v.id, "information": v.information, "status": v.status,
                          "valid_from": v.valid_from.isoformat(), "valid_until": v.valid_until.isoformat() if v.valid_until else None,
                          "reason": v.reason, "source": v.source} for v in versions],
            "connected_memories": [memory_json(item) for item in connected]}


@app.put("/api/memories/{memory_id}")
def update_memory(memory_id: str, payload: MemoryUpdate, db: Session = Depends(get_db),
                  user: User = Depends(current_user)):
    memory = db.query(Memory).filter(Memory.id == memory_id, Memory.user_id == user.id).first()
    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")
    changed_fact = payload.information is not None and payload.information != memory.information
    changed_status = payload.status is not None and payload.status != memory.status
    requested_valid_from = normalize_datetime(payload.valid_from)
    changed_validity = requested_valid_from is not None and requested_valid_from != memory.valid_from
    now = datetime.now()
    effective_valid_from = requested_valid_from or now
    if (changed_fact or changed_validity) and effective_valid_from < memory.valid_from:
        raise HTTPException(
            status_code=422,
            detail="A replacement fact cannot start before the current validity period. Add it as a separate memory instead.",
        )
    if changed_fact or changed_status or changed_validity:
        db.add(MemoryVersion(
            id=str(uuid.uuid4()), memory_id=memory.id, information=memory.information,
            status=memory.status, valid_from=memory.valid_from,
            valid_until=effective_valid_from if changed_fact or changed_validity else now,
            reason=payload.reason or "Manual edit", source=memory.source,
        ))
    if payload.information is not None:
        memory.information = payload.information
        if changed_fact:
            parsed = rule_extract(payload.information)[0]
            memory.entity = parsed.entity
            memory.subject = parsed.predicate
            memory.fact_value = parsed.value[:1000]
            memory.fact_context = parsed.context[:255]
            memory.valid_from = effective_valid_from
            memory.valid_until = None
            memory.status = "active"
    if payload.category is not None: memory.category = payload.category
    if payload.confidence is not None: memory.confidence = payload.confidence
    if payload.status is not None and not changed_fact:
        memory.status = payload.status
        memory.valid_until = now if payload.status in {"historical", "archived"} else None
    if changed_validity and not changed_fact:
        memory.valid_from = effective_valid_from
    audit(db, user.id, "update_memory", "memory", memory.id,
          f"Memory updated: {payload.reason or 'Manual edit'}")
    db.commit()
    db.refresh(memory)
    return memory_json(memory)


@app.post("/api/memories/{memory_id}/archive")
def archive_memory(memory_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    memory = db.query(Memory).filter(Memory.id == memory_id, Memory.user_id == user.id).first()
    if not memory:
        raise HTTPException(status_code=404, detail="Memory not found")
    now = datetime.now()
    if memory.status != "archived":
        db.add(MemoryVersion(id=str(uuid.uuid4()), memory_id=memory.id, information=memory.information,
                             status=memory.status, valid_from=memory.valid_from, valid_until=now,
                             reason="Archived", source=memory.source))
    memory.status = "archived"
    memory.valid_until = now
    audit(db, user.id, "archive_memory", "memory", memory.id, "Memory archived")
    db.commit()
    return memory_json(memory)


def _is_question(text: str) -> bool:
    lower = text.strip().casefold()
    return lower.endswith("?") or lower.startswith((
        "who ", "what ", "when ", "where ", "why ", "how ", "which ",
        "summarize", "summary", "compare ", "tell me", "list ",
        "show me", "did we", "do we", "was ", "were ",
    ))


def _query_terms(text: str) -> set[str]:
    ignored = {
        "who", "what", "when", "where", "why", "how", "which", "does", "did",
        "the", "our", "company", "currently", "use", "uses", "used", "about",
        "tell", "me", "show", "list", "summary", "summarize", "compare", "please",
        "we", "in", "on", "at", "is", "was", "were", "and", "for", "to",
        "a", "an", "are", "before", "from", "has", "have", "it", "my", "of",
        "previous", "previously", "their", "this", "with",
    }
    terms = {item.casefold() for item in re.findall(r"[A-Za-z0-9+#.-]+", text)}
    if "db" in terms:
        terms.remove("db")
        terms.add("database")
    return {term for term in terms if term not in ignored and len(term) > 2}


def _historical_records(db: Session, user: User, query: str):
    month = re.search(
        r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\s+(\d{4})\b",
        query, re.IGNORECASE,
    )
    if not month:
        memories = db.query(Memory).filter(
            Memory.user_id == user.id, Memory.status.in_(["historical", "context-dependent"])
        ).all()
        records = [memory_json(memory) for memory in memories]
        versions = db.query(MemoryVersion, Memory).join(
            Memory, Memory.id == MemoryVersion.memory_id
        ).filter(Memory.user_id == user.id).all()
        for version, memory in versions:
            records.append({
                "id": version.memory_id, "information": version.information,
                "category": memory.category, "entity": memory.entity, "subject": memory.subject,
                "source": version.source or memory.source,
                "confidence": float(memory.confidence or 0), "status": version.status,
                "verification_status": "historical", "original_statement": version.information,
                "valid_from": version.valid_from.isoformat(),
                "valid_until": version.valid_until.isoformat() if version.valid_until else None,
                "created_at": version.created_at.isoformat(),
                "updated_at": version.created_at.isoformat(),
            })
        return records

    start = datetime.strptime(f"{month.group(1)} {month.group(2)}", "%B %Y")
    end = (start.replace(day=28) + timedelta(days=4)).replace(day=1)
    records = []
    memories = db.query(Memory).filter(Memory.user_id == user.id).all()
    for memory in memories:
        if memory.valid_from < end and (memory.valid_until is None or memory.valid_until > start):
            records.append(memory_json(memory))
    versions = db.query(MemoryVersion, Memory).join(Memory, Memory.id == MemoryVersion.memory_id).filter(
        Memory.user_id == user.id, MemoryVersion.valid_from < end,
        or_(MemoryVersion.valid_until.is_(None), MemoryVersion.valid_until > start),
    ).all()
    for version, memory in versions:
        records.append({
            "id": version.memory_id, "information": version.information,
            "category": memory.category, "entity": memory.entity, "subject": memory.subject,
            "source": version.source or memory.source,
            "confidence": float(memory.confidence or 0), "status": version.status,
            "verification_status": "historical", "original_statement": version.information,
            "valid_from": version.valid_from.isoformat(),
            "valid_until": version.valid_until.isoformat() if version.valid_until else None,
            "created_at": version.created_at.isoformat(), "updated_at": version.created_at.isoformat(),
        })
    deduped = {}
    for item in records:
        deduped[(item["id"], item["information"], item["valid_from"])] = item
    return list(deduped.values())


def _rank_memories(db: Session, user: User, query: str):
    preference = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    threshold = float(preference.confidence_threshold) if preference else 0.7
    historical = bool(re.search(r"\b(previous|previously|historical|history|used to|in \w+ \d{4})\b", query, re.I))
    if historical:
        candidates = _historical_records(db, user, query)
    else:
        records = db.query(Memory).filter(
            Memory.user_id == user.id,
            Memory.status.in_(["active", "context-dependent"]),
        ).all()
        candidates = [memory_json(memory) for memory in records]

    terms = _query_terms(query)
    candidates = [candidate for candidate in candidates if float(candidate.get("confidence") or 0) >= threshold]
    if not terms:
        return []
    ranked = []
    for candidate in candidates:
        corpus = " ".join(str(candidate.get(field) or "") for field in (
            "information", "category", "entity", "subject", "status",
        )).casefold()
        words = set(re.findall(r"[a-z0-9+#.-]+", corpus))
        overlap = len(terms & words)
        relevance = overlap / len(terms)
        if overlap and relevance >= 0.3:
            ranked.append((relevance, candidate))
    ranked.sort(key=lambda item: item[0], reverse=True)
    return [candidate for _, candidate in ranked[:8]]


@app.post("/api/chat")
def chat(payload: ChatRequest, db: Session = Depends(get_db),
         user: User = Depends(ai_request_user)):
    message_text = payload.message.strip()
    if not message_text:
        raise HTTPException(status_code=422, detail="Message cannot be empty")
    if payload.conversation_id:
        conversation = db.query(Conversation).filter(
            Conversation.id == payload.conversation_id, Conversation.user_id == user.id
        ).first()
        if not conversation:
            raise HTTPException(status_code=404, detail="Conversation not found")
    else:
        conversation = Conversation(
            id=str(uuid.uuid4()), user_id=user.id, title=message_text[:80],
        )
        db.add(conversation)
        db.flush()

    db.add(Message(
        id=str(uuid.uuid4()), conversation_id=conversation.id,
        role="user", content=message_text,
    ))
    sources = []
    if _is_question(message_text):
        sources = _rank_memories(db, user, message_text)
        try:
            answer = grounded_answer(message_text, sources)
        except AIServiceError as error:
            db.rollback()
            raise HTTPException(status_code=502, detail=str(error)) from error
        classification = "retrieved" if sources else "insufficient"
    else:
        try:
            facts = extract_facts(message_text)
        except AIServiceError as error:
            db.rollback()
            raise HTTPException(status_code=502, detail=str(error)) from error
        if not facts:
            answer = "I couldn't identify an explicit fact to store. Please rephrase it as a clear statement."
            classification = "insufficient"
        else:
            try:
                results = [
                    store_fact(
                        db, user, fact, "chat", message_text, 0.75,
                        source_reference=f"conversation:{conversation.id}",
                    )
                    for fact in facts
                ]
            except AIServiceError as error:
                db.rollback()
                raise HTTPException(status_code=502, detail=str(error)) from error
            classifications = [result[0] for result in results]
            sources = [memory_json(result[1]) for result in results]
            if "conflict" in classifications:
                answer = "I found information that may conflict with an existing memory. It is marked for review; the previous record was preserved."
                classification = "conflict"
            elif all(value == "duplicate" for value in classifications):
                answer = "This information is already stored; I recorded the new source."
                classification = "duplicate"
            else:
                answer = f"I extracted and stored {len(results)} fact{'s' if len(results) != 1 else ''}. Review their source and confidence in Memory Explorer."
                classification = "new"

    db.add(Message(
        id=str(uuid.uuid4()), conversation_id=conversation.id,
        role="assistant", content=answer,
    ))
    audit(db, user.id, "chat", "conversation", conversation.id, message_text)
    db.commit()
    return {
        "conversation_id": conversation.id,
        "answer": answer,
        "classification": classification,
        "sources": sources,
        "ai_mode": "openai" if is_configured() else "deterministic_demo",
    }


@app.get("/api/chat/history")
def chat_history(db: Session = Depends(get_db), user: User = Depends(current_user)):
    conversations = db.query(Conversation).filter(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc()).all()
    result = []
    for conversation in conversations:
        messages = db.query(Message).filter(Message.conversation_id == conversation.id).order_by(Message.created_at).all()
        result.append({"id": conversation.id, "title": conversation.title,
                       "messages": [{"id": m.id, "role": m.role, "content": m.content,
                                     "created_at": m.created_at.isoformat()} for m in messages]})
    return result


@app.get("/api/conflicts")
def list_conflicts(db: Session = Depends(get_db), user: User = Depends(current_user)):
    conflicts = db.query(MemoryConflict).filter(MemoryConflict.user_id == user.id).order_by(MemoryConflict.created_at.desc()).all()
    result = []
    for conflict in conflicts:
        old_memory = db.query(Memory).filter(Memory.id == conflict.memory_id, Memory.user_id == user.id).first()
        new_memory = db.query(Memory).filter(
            Memory.id == conflict.new_memory_id, Memory.user_id == user.id
        ).first() if conflict.new_memory_id else None
        result.append({
            "id": conflict.id, "memory_id": conflict.memory_id,
            "new_memory_id": conflict.new_memory_id,
            "conflict_type": conflict.conflict_type, "status": conflict.status,
            "details": conflict.details, "recommendation": conflict.recommendation,
            "created_at": conflict.created_at.isoformat(),
            "old_memory": memory_json(old_memory) if old_memory else None,
            "new_memory": memory_json(new_memory) if new_memory else None,
        })
    return result


@app.post("/api/conflicts/{conflict_id}/resolve")
def resolve_conflict(conflict_id: str, payload: ConflictResolve, db: Session = Depends(get_db),
                     user: User = Depends(current_user)):
    conflict = db.query(MemoryConflict).filter(MemoryConflict.id == conflict_id,
                                               MemoryConflict.user_id == user.id).first()
    if not conflict:
        raise HTTPException(status_code=404, detail="Conflict not found")
    if conflict.status == "resolved":
        raise HTTPException(status_code=409, detail="Conflict is already resolved")
    old = db.query(Memory).filter(Memory.id == conflict.memory_id, Memory.user_id == user.id).first()
    new = db.query(Memory).filter(Memory.id == conflict.new_memory_id, Memory.user_id == user.id).first() if conflict.new_memory_id else None
    if not old or (payload.action != "unresolved" and not new):
        raise HTTPException(status_code=409, detail="Conflict memory records are no longer available")
    now = datetime.now()
    if payload.action == "accept_new" and old and new:
        db.add(MemoryVersion(id=str(uuid.uuid4()), memory_id=old.id, information=old.information,
                             status=old.status, valid_from=old.valid_from,
                             valid_until=now, reason="Accepted new information", source=old.source))
        old.status = "historical"
        old.valid_until = now
        new.status = "active"
        new.valid_from = now
        new.valid_until = None
    elif payload.action == "reject_new" and new:
        new.status = "archived"
        new.valid_until = now
    elif payload.action == "keep_context" and old and new:
        old.status = "context-dependent"
        new.status = "context-dependent"
    elif payload.action == "manual_review" and old and new:
        old.status = "disputed"
        new.status = "disputed"

    conflict.status = "resolved" if payload.action in {"accept_new", "keep_context", "reject_new"} else "pending"
    db.add(ConflictResolution(id=str(uuid.uuid4()), conflict_id=conflict.id, user_id=user.id,
                              action=payload.action, notes=payload.notes))
    audit(db, user.id, "resolve_conflict", "conflict", conflict.id,
          f"{payload.action}: {payload.notes or ''}")
    db.commit()
    return {"status": conflict.status, "action": payload.action}


@app.get("/api/conflicts/{conflict_id}/history")
def conflict_history(conflict_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    conflict = db.query(MemoryConflict).filter(
        MemoryConflict.id == conflict_id, MemoryConflict.user_id == user.id
    ).first()
    if not conflict:
        raise HTTPException(status_code=404, detail="Conflict not found")
    events = db.query(ConflictResolution).filter(
        ConflictResolution.conflict_id == conflict.id,
        ConflictResolution.user_id == user.id,
    ).order_by(ConflictResolution.created_at.desc()).all()
    return [{
        "id": item.id, "action": item.action, "notes": item.notes,
        "created_at": item.created_at.isoformat(),
    } for item in events]


@app.get("/api/timeline")
def timeline(db: Session = Depends(get_db), user: User = Depends(current_user)):
    records = []
    memories = db.query(Memory).filter(Memory.user_id == user.id).all()
    for memory in memories:
        item = memory_json(memory)
        item.update({"date": item["valid_from"], "reason": "Recorded memory"})
        records.append(item)
    versions = db.query(MemoryVersion).join(Memory, Memory.id == MemoryVersion.memory_id).filter(
        Memory.user_id == user.id
    ).all()
    for version in versions:
        records.append({
            "id": f"{version.memory_id}:{version.id}", "memory_id": version.memory_id,
            "information": version.information, "category": "", "entity": "", "subject": "",
            "source": version.source, "confidence": 0, "status": version.status,
            "verification_status": "historical", "original_statement": version.information,
            "valid_from": version.valid_from.isoformat(),
            "valid_until": version.valid_until.isoformat() if version.valid_until else None,
            "created_at": version.created_at.isoformat(),
            "updated_at": version.created_at.isoformat(),
            "date": version.valid_from.isoformat(), "reason": version.reason or "Previous version",
        })
    unique = {}
    for record in records:
        key = (record["memory_id"] if "memory_id" in record else record["id"].split(":")[0],
               record["information"], record["valid_from"], record["valid_until"])
        unique[key] = record
    return sorted(unique.values(), key=lambda item: item["date"] or "")


@app.get("/api/timeline/date")
def timeline_date(date: str = Query(...), db: Session = Depends(get_db), user: User = Depends(current_user)):
    try:
        selected_date = datetime.fromisoformat(date).date()
    except ValueError:
        raise HTTPException(status_code=422, detail="Use an ISO date such as 2026-01-01")
    start = datetime.combine(selected_date, datetime.min.time())
    end = start + timedelta(days=1)
    records = []
    memories = db.query(Memory).filter(
        Memory.user_id == user.id, Memory.valid_from < end,
        or_(Memory.valid_until.is_(None), Memory.valid_until > start),
    ).all()
    for memory in memories:
        records.append(memory_json(memory))
    versions = db.query(MemoryVersion).join(Memory, Memory.id == MemoryVersion.memory_id).filter(
        Memory.user_id == user.id, MemoryVersion.valid_from < end,
        or_(MemoryVersion.valid_until.is_(None), MemoryVersion.valid_until > start),
    ).all()
    for version in versions:
        records.append({
            "id": version.memory_id, "information": version.information,
            "category": "", "entity": "", "subject": "", "source": version.source,
            "confidence": 0.0, "status": version.status,
            "verification_status": "historical", "original_statement": version.information,
            "valid_from": version.valid_from.isoformat(),
            "valid_until": version.valid_until.isoformat() if version.valid_until else None,
            "created_at": version.created_at.isoformat(),
            "updated_at": version.created_at.isoformat(),
        })
    unique = {}
    for record in records:
        key = (record["id"], record["information"], record["valid_from"])
        unique[key] = record
    return list(unique.values())


@app.get("/api/graph")
def graph(db: Session = Depends(get_db), user: User = Depends(current_user)):
    memories = db.query(Memory).filter(Memory.user_id == user.id).all()
    nodes = [{"id": m.id, "label": m.information[:45],
              "category": m.category, "status": m.status} for m in memories]
    edges = []
    relations = db.query(MemoryRelationship).join(
        Memory, Memory.id == MemoryRelationship.source_memory_id
    ).filter(Memory.user_id == user.id).all()
    for relation in relations:
        edges.append({"id": relation.id, "source": relation.source_memory_id,
                      "target": relation.target_memory_id,
                      "label": relation.label or relation.relationship_type,
                      "type": relation.relationship_type})
    return {"nodes": nodes, "edges": edges}


@app.post("/api/relationships")
def create_relationship(payload: RelationshipCreate, db: Session = Depends(get_db),
                        user: User = Depends(current_user)):
    if payload.source_memory_id == payload.target_memory_id:
        raise HTTPException(status_code=422, detail="A relationship requires two different memories")
    memories = db.query(Memory).filter(
        Memory.user_id == user.id,
        Memory.id.in_([payload.source_memory_id, payload.target_memory_id]),
    ).all()
    if len(memories) != 2:
        raise HTTPException(status_code=404, detail="One or both memories were not found")
    existing = db.query(MemoryRelationship).filter(
        MemoryRelationship.source_memory_id == payload.source_memory_id,
        MemoryRelationship.target_memory_id == payload.target_memory_id,
        MemoryRelationship.relationship_type == payload.relationship_type,
    ).first()
    if existing:
        return {"id": existing.id, "status": "exists"}
    relation = MemoryRelationship(
        id=str(uuid.uuid4()), source_memory_id=payload.source_memory_id,
        target_memory_id=payload.target_memory_id,
        relationship_type=payload.relationship_type, label=payload.label,
    )
    db.add(relation)
    audit(db, user.id, "create_relationship", "memory_relationship", relation.id, payload.relationship_type)
    db.commit()
    return {"id": relation.id, "status": "created"}


@app.get("/api/settings")
def settings(db: Session = Depends(get_db), user: User = Depends(current_user)):
    db.execute(text("SELECT 1"))
    preferences = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    return {
        "ai": {"provider": "OpenAI", "configured": is_configured(),
               "model": os.getenv("OPENAI_MODEL", "gpt-4o-mini")},
        "database": {"provider": "MySQL 8.0", "name": os.getenv("MYSQL_DATABASE", "memorymesh_db"),
                     "status": "connected"},
        "confidence_threshold": float(preferences.confidence_threshold) if preferences else 0.7,
        "retention_days": preferences.retention_days if preferences else 0,
        "profile": {"name": user.name, "email": user.email, "role": user.role},
    }


@app.post("/api/settings/ai/validate")
def validate_ai_connection(user: User = Depends(ai_request_user)):
    if not is_configured():
        raise HTTPException(status_code=409, detail="OPENAI_API_KEY is missing from the backend environment.")
    try:
        model = validate_connection()
    except AIServiceError as error:
        raise HTTPException(status_code=502, detail=str(error)) from error
    return {"status": "validated", "provider": "OpenAI", "model": model}


@app.put("/api/settings")
def update_settings(payload: SettingsUpdate, db: Session = Depends(get_db),
                    user: User = Depends(current_user)):
    preferences = db.query(UserPreference).filter(UserPreference.user_id == user.id).first()
    if not preferences:
        preferences = UserPreference(user_id=user.id)
        db.add(preferences)
    preferences.confidence_threshold = payload.confidence_threshold
    if payload.retention_days is not None:
        preferences.retention_days = payload.retention_days
    audit(db, user.id, "update_settings", "user_preferences", user.id, "Memory preferences updated")
    db.commit()
    return {"confidence_threshold": preferences.confidence_threshold,
            "retention_days": preferences.retention_days}
